"""Run a repository script that trains with multiprocessing.Pool, with at most N workers at once.

  python pool_limit.py 4 scripts/polish_rl_ablation.py --days ... --out ...

scripts/polish_rl_ablation.py starts one process per training job (15), each loading torch;
on a 16 GB computer that runs out of memory. Every job seeds itself, so the number of workers
changes the run time, not the result; the comparison with the recorded result checks this.
The repository script is not changed: it is imported as a module and its Pool is capped.
"""
import importlib.util
import multiprocessing
import sys
from pathlib import Path


def main():
    workers, script, *args = sys.argv[1:]
    path = Path(script).resolve()
    name = path.stem
    sys.path.insert(0, str(path.parent))            # worker processes import the script by this name
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    cap = int(workers)
    module.Pool = lambda n=None, *a, **k: multiprocessing.Pool(min(n or cap, cap), *a, **k)
    sys.argv = [str(path), *args]
    return module.main()


if __name__ == '__main__':
    sys.exit(main())
