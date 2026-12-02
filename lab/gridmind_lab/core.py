"""The ENTSO-E token store, background workers and repository processes for the Qt pages."""
import os
import traceback

import keyring
from PySide6.QtCore import (
    QObject,
    QProcess,
    QProcessEnvironment,
    QRunnable,
    QThreadPool,
    Signal,
)

from .config import OUTPUT, PYTHON, REPO, output
from .engine.protocol import protocol_frozen  # noqa: F401  re-exported for the pages


def output_root():
    """Screenshots, figures, runs and finance results go to the app's own folder, outside the repo."""
    for sub in ('screenshots', 'figures', 'runs', 'finance', 'logs'):
        output(sub)
    return OUTPUT


# ---------------------------------------------------------------- token
# Kept in the Windows Credential Manager (keyring); never written to a file or the repo.
SERVICE, ACCOUNT = 'GridMind ENTSO-E', 'security-token'


def get_token():
    return keyring.get_password(SERVICE, ACCOUNT) or os.environ.get('ENTSOE_TOKEN')


def set_token(value):
    keyring.set_password(SERVICE, ACCOUNT, value.strip())


def delete_token():
    try:
        keyring.delete_password(SERVICE, ACCOUNT)
    except keyring.errors.PasswordDeleteError:
        pass


def token_source():
    if keyring.get_password(SERVICE, ACCOUNT):
        return 'Windows Credential Manager'
    if os.environ.get('ENTSOE_TOKEN'):
        return 'ENTSOE_TOKEN environment variable'
    return None


# ---------------------------------------------------------------- workers
class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


_RUNNING = set()   # Python owns the running tasks, so their signals live until the result is delivered


class Task(QRunnable):
    """Run fn(*args) on a worker thread; done(result) or failed(message) on the GUI thread."""

    def __init__(self, fn, *args):
        super().__init__()
        self.setAutoDelete(False)
        self.fn, self.args, self.signals = fn, args, _Signals()

    def run(self):
        try:
            result, message = self.fn(*self.args), None
        except Exception as e:  # noqa: BLE001  any failure is shown to the user instead of crashing the app
            result, message = None, f'{type(e).__name__}: {e}\n\n{traceback.format_exc(limit=4)}'
        try:
            if message is None:
                self.signals.done.emit(result)
            else:
                self.signals.failed.emit(message)
        except RuntimeError:          # the app closed while the task ran: nobody is waiting for the result
            pass


def run_task(fn, *args, done=None, failed=None):
    task = Task(fn, *args)
    _RUNNING.add(task)
    task.signals.done.connect(lambda _r: _RUNNING.discard(task))
    task.signals.failed.connect(lambda _m: _RUNNING.discard(task))
    if done:
        task.signals.done.connect(done)
    if failed:
        task.signals.failed.connect(failed)
    QThreadPool.globalInstance().start(task)
    return task


def python_process(args, on_output, on_finished, token=None):
    """Run a repository script with PYTHONPATH=src; output is streamed line by line."""
    proc = QProcess()
    proc.setWorkingDirectory(str(REPO))
    env = QProcessEnvironment.systemEnvironment()
    env.insert('PYTHONPATH', str(REPO / 'src'))
    env.insert('PYTHONIOENCODING', 'utf-8')
    if token:
        env.insert('ENTSOE_TOKEN', token)          # passed in the environment, never on the command line
    proc.setProcessEnvironment(env)
    proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
    proc.readyReadStandardOutput.connect(
        lambda: on_output(bytes(proc.readAllStandardOutput()).decode('utf-8', 'replace')))
    proc.finished.connect(lambda code, _status: on_finished(code))
    proc.start(str(PYTHON), [str(a) for a in args])
    return proc
