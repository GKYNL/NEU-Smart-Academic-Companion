"""One-time source setup; uses a private virtual environment, never global pip."""

from pathlib import Path
import subprocess
import sys
import venv

root = Path(__file__).resolve().parents[1]
if not (3, 12) <= sys.version_info < (3, 14):
    raise SystemExit("Python 3.12–3.13 gerekli; Python 3.12 x64 önerilir.")
env = root / ".venv"
python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
if not python.exists():
    print("İlk kurulum: uygulama ortamı hazırlanıyor…", flush=True)
    venv.EnvBuilder(with_pip=True).create(env)
version_check = subprocess.run(
    [str(python), "-c", "import sys; assert (3,12) <= sys.version_info < (3,14)"],
    capture_output=True,
)
if version_check.returncode:
    raise SystemExit(".venv eski bir Python kullanıyor. .venv klasörünü silip run.cmd'yi yeniden açın.")
dependency_check = """
from importlib.metadata import version
import sys

assert version("flet") == "0.28.3"
assert version("flet-desktop") == "0.28.3"
assert version("tzdata") == "2026.5"
if sys.platform == "win32":
    assert version("winotify") == "1.1.0"
"""
check = subprocess.run([str(python), "-c", dependency_check], capture_output=True)
if check.returncode:
    subprocess.run(
        [str(python), "-m", "pip", "install", "-r", str(root / "requirements.txt")], check=True
    )
raise SystemExit(subprocess.call([str(python), str(root / "main.py")], cwd=root))
