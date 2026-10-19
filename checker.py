"""Checks your tasks. Don't edit this file.

    python checker.py              every module: how many tasks pass
    python checker.py 0x01         run the checks of module 0x01
    python checker.py 0x01 2       only task 2 of module 0x01
    python checker.py ci           everything; fails only on a BROKEN task (not-started tasks are fine). Used by CI.

A task that passes stays yours to commit:  git add -A  then  git commit -m "0x01 task 2: ..."
"""
import importlib.util
import json
import os
import sys
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
PROGRESS = ROOT / ".progress.json"

MODULES = {
    "0x00": "0x00-introduction",
    "0x01": "0x01-adapters",
    "0x02": "0x02-gateway",
    "0x03": "0x03-agent",
    "0x04": "0x04-rag",
    "0x05": "0x05-api",
    "0x06": "0x06-observability",
    "0x07": "0x07-bring_your_own_model",
    "0x08": "0x08-deploy",
    "0x09": "0x09-final_service",
}
MARK = {"PASS": "[OK]  ", "TODO": "[TODO]", "FAIL": "[FAIL]", "ERROR": "[ERR] ", "TIMEOUT": "[TIME]"}


def _run_one(fn, seconds=30):
    """Run one check in a thread, so an infinite loop becomes TIMEOUT instead of a frozen terminal."""
    box = {}

    def target():
        try:
            fn()
            box["r"] = ("PASS", "")
        except NotImplementedError as e:
            box["r"] = ("TODO", str(e))
        except AssertionError as e:
            box["r"] = ("FAIL", str(e) or _where(e))
        except BaseException as e:  # noqa: BLE001 - your code may raise anything
            box["r"] = ("ERROR", f"{type(e).__name__}: {e}\n{_where(e)}")

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(seconds)
    return box.get("r", ("TIMEOUT", f"still running after {seconds}s: an infinite loop?"))


def _where(e):
    frames = [f for f in traceback.extract_tb(e.__traceback__) if "checker.py" not in f.filename]
    return "".join(traceback.format_list(frames[-2:])).rstrip()


def _tests(key):
    path = ROOT / MODULES[key] / "tests" / f"test_{key}.py"
    spec = importlib.util.spec_from_file_location(f"test_{key}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return [(n, f) for n, f in vars(mod).items() if n.startswith("test_task_") and callable(f)]


def _progress():
    try:
        return json.loads(PROGRESS.read_text())
    except (OSError, ValueError):
        return {}


def run(key, only=None, quiet=False):
    """Returns {task: status} for the module (worst status of the task's checks)."""
    try:
        tests = _tests(key)
    except Exception as e:  # noqa: BLE001
        print(f"\n== {MODULES[key]} ==\n  [ERR]  the checks can't load: {type(e).__name__}: {e}")
        return {"load": "ERROR"}
    if only is not None:
        tests = [(n, f) for n, f in tests if n.split("_")[2] == str(only)]
    if not quiet:
        print(f"\n== {MODULES[key]} ==")
    order = ["PASS", "TODO", "FAIL", "TIMEOUT", "ERROR"]
    result = {}
    for name, fn in tests:
        task = name.split("_")[2]
        status, msg = _run_one(fn, getattr(fn, "timeout", 30))
        if not quiet:
            print(f"  {MARK[status]} task {task}: {name.split('_', 3)[3].replace('_', ' ')}")
            if status != "PASS" and msg:
                print("         " + msg.replace("\n", "\n         "))
        result[task] = max(result.get(task, "PASS"), status, key=order.index)
    progress = _progress()
    progress.setdefault(key, {}).update({t: s == "PASS" for t, s in result.items()})
    PROGRESS.write_text(json.dumps(progress, indent=2))
    if not quiet:
        print(f"  -> {sum(s == 'PASS' for s in result.values())}/{len(result)} tasks passing")
    return result


def main():
    sys.stdout.reconfigure(errors="replace")
    args = sys.argv[1:]
    if sys.version_info < (3, 12):
        print("This course needs Python 3.12 or newer.")
        return 2
    if not args:
        print(__doc__)
        p = _progress()
        for key, folder in MODULES.items():
            done = p.get(key, {})
            print(f"  {folder:<32} {sum(done.values())}/{len(done)} tasks passing" if done else f"  {folder:<32} not run yet")
        return 0
    if args[0] == "ci":
        broken = [(k, t, s) for k in MODULES for t, s in run(k, quiet=True).items() if s not in ("PASS", "TODO")]
        for k, t, s in broken:
            print(f"[{s}] {k} task {t}")
        print("[OK] nothing broken" if not broken else f"\n{len(broken)} broken task(s): run `python checker.py <module>`")
        sys.stdout.flush()
        os._exit(1 if broken else 0)
    if args[0] not in MODULES:
        print(f"Unknown module {args[0]!r}. Valid: {', '.join(MODULES)}, ci")
        return 2
    result = run(args[0], args[1] if len(args) > 1 else None)
    ok = result and all(s == "PASS" for s in result.values())
    print("\n[OK] ALL CHECKS PASSED: commit your work." if ok else "\nRead the message under each task, fix, run again.")
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    sys.exit(main())
