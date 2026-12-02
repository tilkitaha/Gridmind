"""Windows Task Scheduler entries for the two daily live steps (installed only when the user asks).

commit at 10:00 Warsaw (two hours before the gate), score at 14:30 Warsaw (after publication),
and both again two minutes after every Windows sign-in and every unlock of the screen, so a day
starts as soon as the computer does (waking from sleep ends at the lock screen, which is not a
sign-in). The daily runs wake a sleeping computer when Windows allows wake timers. Times are
converted to this computer's time zone when installed. A missed run starts as soon as the
computer is on again; a commit after the gate is refused by the engine, and a second commit for
a day that is already committed is refused too, so extra runs are harmless.
"""
import subprocess
from datetime import datetime

import pandas as pd

from ..config import HOME, REPO

FOLDER = '\\GridMind Lab\\'
STEPS = {'commit': '10:00', 'score': '14:30'}
PYTHONW = REPO / '.venv' / 'Scripts' / 'pythonw.exe'


def local_time(warsaw_hhmm, on=None):
    day = (on or pd.Timestamp.now()).date()
    t = pd.Timestamp(f'{day} {warsaw_hhmm}', tz='Europe/Warsaw').tz_convert(datetime.now().astimezone().tzinfo)
    return t.strftime('%H:%M')


def _ps(script):
    return subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script],
                          capture_output=True, text=True, timeout=60)


def install():
    lines = ["$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries "
             "-DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)",
             "$unlock = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskSessionStateChangeTrigger"]
    for step, hhmm in STEPS.items():
        lines += [f"$a = New-ScheduledTaskAction -Execute '{PYTHONW}' -Argument '\"{HOME / 'live_task.py'}\" {step}' "
                  f"-WorkingDirectory '{HOME}'",
                  f"$d = New-ScheduledTaskTrigger -Daily -At '{local_time(hhmm)}'",
                  "$l = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME",
                  "$l.Delay = 'PT2M'",                  # let the network come up first
                  "$u = New-CimInstance -CimClass $unlock -ClientOnly",
                  "$u.StateChange = 8",                 # TASK_SESSION_UNLOCK
                  "$u.UserId = $env:USERNAME",
                  "$u.Delay = 'PT2M'",
                  "$t = @($d, $l, $u)",
                  f"Register-ScheduledTask -TaskPath '{FOLDER}' -TaskName '{step}' -Action $a -Trigger $t "
                  f"-Settings $s -Description 'GridMind Lab live paper test: {step}' -Force | Out-Null"]
    r = _ps('; '.join(lines))
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return status()


def remove():
    r = _ps(f"Get-ScheduledTask -TaskPath '{FOLDER}' -ErrorAction SilentlyContinue | "
            "Unregister-ScheduledTask -Confirm:$false")
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return status()


def status():
    """{step: 'next run ... · last result ...'} for the installed steps."""
    r = _ps(f"Get-ScheduledTask -TaskPath '{FOLDER}' -ErrorAction SilentlyContinue | ForEach-Object {{ "
            "$i = $_ | Get-ScheduledTaskInfo; "
            "'{0}|{1:yyyy-MM-dd HH:mm}|{2:yyyy-MM-dd HH:mm}|{3}' -f $_.TaskName, $i.NextRunTime, $i.LastRunTime, $i.LastTaskResult }")
    out = {}
    for line in r.stdout.splitlines():
        if line.count('|') == 3:
            name, nxt, last, code = line.split('|')
            ran = 'never run' if last.startswith('1999') or not last else f'last run {last}, result {code}'
            out[name] = f'next {nxt} · {ran}'
    return out
