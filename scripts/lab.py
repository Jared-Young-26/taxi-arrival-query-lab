"""One command from a fresh clone to a running Query Lab.

    ./run.sh                 (macOS/Linux)       .\\run.ps1              (Windows PowerShell)
    python scripts/lab.py    (any OS, Python 3.12)

Steps, each skipped when its result is already present and valid:

  1. Python environment  create .venv with this interpreter and install requirements.txt
  2. Evidence            verify the SHA256-pinned v0.1.0 evidence; download it only if something is missing
  3. Lab database        build outputs/lab.db from that evidence, with the CPU reissue of the frozen model
  4. Offline pages       build outputs/query-lab.html and outputs/query-lab-classroom.html (--verify-inference)
  5. Baseline guard      check the 80% start-plus-13-minute cohort counts against the tracked receipt
  6. Lab server          serve http://127.0.0.1:8010 until Ctrl+C

Nothing is retrained by default: every forecast comes from the pinned release and is checked against it.
``--retrain`` opts in to the exploratory weather-on/off retrain and deadline-curve fit. Those write only
to outputs/retrain/, never to the pinned evidence or to the folders the lab database reads, and the
evidence hashes are re-verified afterwards.

The script uses only the standard library so it can run before the environment exists. Paths are
relative to the repository root, which it changes into first.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
VENV = Path(".venv")
STAMP = VENV / ".requirements.sha256"
LAB_DB = Path("outputs/lab.db")
PAGES = (("taxi_arrival.query_lab", Path("outputs/query-lab.html")),
         ("taxi_arrival.classroom_demo", Path("outputs/query-lab-classroom.html")))
RECEIPT = Path("experiments/results/query-lab-verification.json")
RETRAIN_DIR = Path("outputs/retrain")
UNAVAILABLE_EXIT = 3  # scripts/fetch_data.py: no route reached the release asset
REQUIRED_PYTHON = (3, 12)


class Stop(Exception):
    """A step cannot continue; the message tells the reader what to do."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def say(message=""):
    print(message, flush=True)


def step(number, total, title):
    say(f"\n[{number}/{total}] {title}")


def venv_python():
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def env():
    """Subprocess environment: the checkout's own src/ first, so a stale editable install elsewhere can't win."""
    values = dict(os.environ)
    values["PYTHONPATH"] = os.pathsep.join(["src", *filter(None, [values.get("PYTHONPATH")])])
    values.setdefault("PYTHONUTF8", "1")
    return values


def run(*args, check=True, **kwargs):
    shown = [str(arg) for arg in args]
    if "-c" in shown:  # inline helper scripts: show the interpreter, not the code
        shown = shown[:shown.index("-c") + 1] + ["<inline check>"]
    say("  $ " + " ".join(shown))
    result = subprocess.run([str(arg) for arg in args], env=env(), **kwargs)
    if check and result.returncode:
        raise Stop(f"Command failed with exit code {result.returncode}: {' '.join(map(str, args))}",
                   result.returncode)
    return result


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


# 1. Python environment ---------------------------------------------------------------------------------

def ensure_environment(python, use_current):
    if use_current:
        say(f"  Using the current interpreter: {sys.executable}")
        return Path(sys.executable)
    if sys.version_info[:2] != REQUIRED_PYTHON:
        raise Stop(f"Python {'.'.join(map(str, REQUIRED_PYTHON))} is required to create .venv; this is "
                   f"{sys.version.split()[0]}. Install Python 3.12 and rerun (run.sh/run.ps1 look for it), "
                   "or pass --python-ok with an environment you prepared yourself.")
    if not python.exists():
        say("  Creating .venv")
        run(sys.executable, "-m", "venv", VENV)
    wanted = sha256(Path("requirements.txt"))
    if STAMP.exists() and STAMP.read_text().strip() == wanted:
        say("  .venv already has requirements.txt installed")
        return python
    say("  Installing pinned requirements (first run downloads PyTorch and friends; this can take minutes)")
    run(python, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip")
    run(python, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt")
    STAMP.write_text(wanted + "\n")
    return python


# 2. Evidence -------------------------------------------------------------------------------------------

def ensure_evidence(python, from_dir, raw):
    args = [python, "scripts/fetch_data.py", "--bundle", "all" if raw else "evidence"]
    if from_dir:
        args += ["--from-dir", from_dir]
    result = run(*args, check=False)
    if result.returncode == UNAVAILABLE_EXIT:
        raise Stop("The evidence release could not be downloaded; see the instructions above. Nothing was "
                   "built.", UNAVAILABLE_EXIT)
    if result.returncode:
        raise Stop("Evidence restore failed; see the message above. Changed local files are never overwritten: "
                   "move them aside explicitly if you want the pinned snapshot back.", result.returncode)
    if not (Path("outputs") / "transformer-weather-v2-final").is_dir():
        say("  Note: outputs/transformer-weather-v2-final is not in the pinned release, so the lab's exploratory "
            "weather-on/off panel will be empty. Everything else is unaffected.")


# 3. Lab database ---------------------------------------------------------------------------------------

def database_current(python):
    if not LAB_DB.exists():
        return "missing"
    try:
        with sqlite3.connect(f"file:{LAB_DB.as_posix()}?mode=ro", uri=True) as connection:
            meta = {key: json.loads(value) for key, value in connection.execute("SELECT key, value FROM meta")}
    except sqlite3.Error as error:
        return f"unreadable ({error})"
    expected = run(python, "-c", "from taxi_arrival.lab_db import SCHEMA_VERSION as v; print(v)",
                   capture_output=True, text=True).stdout.strip()
    release = json.loads(Path("data/manifest.json").read_text())["release_tag"]
    if str(meta.get("schema_version")) != expected:
        return f"schema {meta.get('schema_version')} but the code expects {expected}"
    if meta.get("evidence_release") != release:
        return f"built from {meta.get('evidence_release')}, manifest pins {release}"
    if not meta.get("inference_scope"):
        return "built without the frozen-model reissue"
    return None


def ensure_database(python, rebuild):
    reason = "rebuild requested" if rebuild else database_current(python)
    if reason is None:
        say(f"  {LAB_DB.as_posix()} is current (schema, release and inference match); reusing it")
        return
    say(f"  Building {LAB_DB.as_posix()}: {reason}. The CPU reissue of every state takes a few minutes.")
    run(python, "-m", "taxi_arrival.lab_db", "build", "--inference", stdout=subprocess.DEVNULL)


# 4. Offline pages --------------------------------------------------------------------------------------

def ensure_pages(python, rebuild):
    for module, output in PAGES:
        if output.exists() and not rebuild:
            say(f"  {output.as_posix()} exists; reusing it (--rebuild to regenerate)")
            continue
        run(python, "-m", module, "--verify-inference", "--output", output, stdout=subprocess.DEVNULL)


# 5. Baseline guard -------------------------------------------------------------------------------------

def guard_baseline(python, pages_built):
    """The 12 defended cohort counts must match the tracked receipt, from the database and the page receipt."""
    expected = {(row["city"], row["minute"]): (row["eligible"], row["selected"])
                for row in json.loads(RECEIPT.read_text())["counts_at_80_percent"]}
    script = ("import json,sys\nfrom taxi_arrival.lab_db import LabDB\nlab=LabDB(sys.argv[1])\n"
              "cells=json.loads(sys.argv[2])\nout=[]\n"
              "for city,minute in cells:\n q=lab.query(city,minute)\n out.append([city,minute,q['eligible'],q['total']])\n"
              "lab.close()\nprint(json.dumps(out))")
    found = run(python, "-c", script, LAB_DB, json.dumps(list(expected)), capture_output=True, text=True).stdout
    database = {(city, minute): (eligible, total) for city, minute, eligible, total in json.loads(found)}
    problems = [f"lab.db {city} minute {minute}: {database[city, minute]} vs receipt {counts}"
                for (city, minute), counts in expected.items() if database[city, minute] != counts]
    page_receipt = PAGES[0][1].with_suffix(".json")
    if pages_built and page_receipt.exists():
        built = {(row["city"], row["minute"]): (row["eligible"], row["selected"])
                 for row in json.loads(page_receipt.read_text())["counts_at_80_percent"]}
        problems += [f"query-lab.json {key}: {built.get(key)} vs receipt {counts}"
                     for key, counts in expected.items() if built.get(key) != counts]
    if problems:
        raise Stop("Baseline counts differ from experiments/results/query-lab-verification.json:\n  " +
                   "\n  ".join(problems))
    xian = expected["Xi'an", 8]
    say(f"  All {len(expected)} city/checkpoint cohorts match the receipt at 80%, start + 13 min "
        f"(e.g. Xi'an minute 8: {xian[1]:,} of {xian[0]:,}).")


# Optional steps ----------------------------------------------------------------------------------------

def run_tests(python):
    run(python, "-m", "unittest", "discover", "-s", "tests")
    node = shutil.which("node")
    if not node:
        say("  Node.js not found; skipping the browser-page tests (tests/*.test.cjs).")
        return
    run(node, "--test", *sorted(str(path.as_posix()) for path in Path("tests").glob("*.test.cjs")))


def retrain(python):
    say("  Exploratory retrain: weather-on/off transformers (2 seeds) and the Xi'an deadline curve.")
    say(f"  Outputs go to {RETRAIN_DIR.as_posix()}/ only. The defended results and the lab database are unchanged.")
    run(python, "-m", "taxi_arrival.transformer_weather", "--output", RETRAIN_DIR / "transformer-weather-v2")
    run(python, "-m", "taxi_arrival.calibration.reliability_v2", "--output", RETRAIN_DIR / "eta-calibration-v2")
    run(python, "scripts/fetch_data.py", "--bundle", "evidence", "--verify-only")
    say("  Pinned evidence still matches every recorded hash after the retrain. Compare the new receipts with "
        "experiments/results/eta-reliability-v2/ before citing anything from them.")


def static_export(python):
    probe = run(python, "-c", "import importlib.util as u; print(bool(u.find_spec('taxi_arrival.lab_static')))",
                capture_output=True, text=True).stdout.strip()
    if probe != "True":
        say("  taxi_arrival.lab_static is not in this checkout yet; skipping the static export.")
        return
    run(python, "-m", "taxi_arrival.lab_static")


# 6. Server ---------------------------------------------------------------------------------------------

def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


def serve(python, port, open_browser):
    if not port_free(port):
        raise Stop(f"Port {port} on 127.0.0.1 is already in use (another lab server?). Stop it or pass --port N.")
    url = f"http://127.0.0.1:{port}"
    say(f"  Starting the lab at {url}  (Ctrl+C to stop)")
    say("  Offline fallbacks: outputs/query-lab.html, then outputs/query-lab-classroom.html")
    process = subprocess.Popen([str(python), "-m", "taxi_arrival.lab_server", "--port", str(port)], env=env())
    if open_browser:
        def opener():
            for _ in range(100):
                if not port_free(port):
                    webbrowser.open(url)
                    return
                time.sleep(0.2)
        threading.Thread(target=opener, daemon=True).start()
    try:
        return process.wait()
    except KeyboardInterrupt:
        return 0
    finally:  # never leave an orphaned server holding the port
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="Default run: verify or restore evidence, build what is missing, serve.")
    parser.add_argument("--from-dir", help="Folder holding the release ZIPs (e.g. shared OneDrive) instead of GitHub")
    parser.add_argument("--raw", action="store_true", help="Also restore the raw trajectory archives (~830 MB)")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild lab.db and the offline pages even if present")
    parser.add_argument("--skip-pages", action="store_true", help="Don't build the offline HTML pages")
    parser.add_argument("--test", action="store_true", help="Run the Python and Node test suites before serving")
    parser.add_argument("--retrain", action="store_true",
                        help="Opt in: exploratory weather retrain + deadline curve, into outputs/retrain/ only")
    parser.add_argument("--static", action="store_true", help="Also run the static export, if present")
    parser.add_argument("--no-serve", action="store_true", help="Stop after building and checking")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--open", action="store_true", help="Open the lab in a browser once it is up")
    parser.add_argument("--python-ok", action="store_true",
                        help="Use the current interpreter and its packages instead of creating .venv")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    total = 6
    try:
        if not args.no_serve and not port_free(args.port):
            raise Stop(f"Port {args.port} on 127.0.0.1 is already in use (another lab server?). "
                       "Stop it or pass --port N.")
        step(1, total, "Python environment")
        python = ensure_environment(venv_python(), args.python_ok)
        step(2, total, "Evidence (SHA256-pinned v0.1.0 release)")
        ensure_evidence(python, args.from_dir, args.raw)
        step(3, total, "Lab database")
        ensure_database(python, args.rebuild)
        step(4, total, "Offline pages")
        if args.skip_pages:
            say("  Skipped (--skip-pages)")
        else:
            ensure_pages(python, args.rebuild)
        step(5, total, "Baseline guard")
        guard_baseline(python, not args.skip_pages)
        if args.static:
            # Export before testing: tests/lab_static.test.cjs reads outputs/lab-site and the parity file.
            say("\n[+] Static export")
            static_export(python)
        if args.test:
            say("\n[+] Tests")
            run_tests(python)
        if args.retrain:
            say("\n[+] Opt-in retrain")
            retrain(python)
        step(6, total, "Lab server")
        if args.no_serve:
            say("  Skipped (--no-serve). Start it later with the same command.")
            return 0
        return serve(python, args.port, args.open)
    except Stop as stop:
        say(f"\nStopped: {stop}")
        return stop.code
    except KeyboardInterrupt:
        say("\nInterrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
