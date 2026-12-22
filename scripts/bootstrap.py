"""Use the project's own Python environment if packages are missing."""

import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def ready():
    try:
        return (
            version("flet") == "0.28.3"
            and version("flet-desktop") == "0.28.3"
            and version("tzdata") == "2026.5"
            and (sys.platform != "win32" or version("winotify") == "1.1.0")
        )
    except PackageNotFoundError:
        return False


def select_python():
    if (3, 12) <= sys.version_info < (3, 14):
        return [sys.executable]
    if sys.platform == "win32":
        for option in ("-3.12", "-3.13"):
            try:
                probe = subprocess.run(["py", option, "-V"], capture_output=True)
            except FileNotFoundError:
                break
            if probe.returncode == 0:
                return ["py", option]
    raise RuntimeError("Install Python 3.12 x64. / Python 3.12 x64 kurun.")


def prepare():
    supported = (3, 12) <= sys.version_info < (3, 14)
    if supported and ready():
        return
    try:
        if Path(sys.prefix).resolve() == ENV:
            if not supported:
                raise RuntimeError("Use a fresh project folder with Python 3.12 x64.")
            print("Installing packages / Paketler kuruluyor...", flush=True)
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
                cwd=ROOT, check=True,
            )
            if not ready():
                raise RuntimeError("Check requirements.txt and restart main.py.")
            return
        if not PYTHON.is_file():
            command = select_python()
            print("First run / İlk kurulum...", flush=True)
            subprocess.run([*command, "-m", "venv", str(ENV)], cwd=ROOT, check=True)
        code = subprocess.call([str(PYTHON), str(ROOT / "main.py"), *sys.argv[1:]], cwd=ROOT)
        raise SystemExit(code)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(error)
        print("Check your connection and folder permissions. / İnterneti ve klasör iznini kontrol edin.")
        if sys.stdin and sys.stdin.isatty():
            input("Press Enter / Enter ile kapatın...")
        raise SystemExit(1) from None
