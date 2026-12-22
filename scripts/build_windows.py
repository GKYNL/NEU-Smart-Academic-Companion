"""Create the portable Windows folder, including its launchers and licenses."""

import argparse
from pathlib import Path
import shutil
import struct
import subprocess
import sys


def build_command(root, output):
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "NEUCompanion",
        "--icon",
        str(root / "assets" / "app.ico"),
        "--version-file",
        str(root / "assets" / "version.txt"),
        "--add-data",
        f"{root / 'assets'};assets",
        "--collect-all",
        "flet_desktop",
        "--collect-data",
        "tzdata",
        "--hidden-import",
        "flet_desktop",
        "--exclude-module",
        "flet_web",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "_pytest",
        "--exclude-module",
        "pygments",
        "--distpath",
        str(output),
        "--workpath",
        str(root / "build" / "pyinstaller"),
        "--specpath",
        str(root / "build"),
        str(root / "main.py"),
    ]


def copy_package_files(root, output):
    for name in ("Demo.cmd",):
        shutil.copy2(root / "scripts" / "windows" / name, output / name)
    for name in ("LICENSE", "LICENSE.txt", "THIRD_PARTY_NOTICES.txt"):
        source = root / name
        if source.is_file():
            shutil.copy2(source, output / name)
    if (root / "licenses").is_dir():
        target = output / "licenses"
        if target.resolve().parent != output.resolve():
            raise SystemExit("Lisans hedefi paket klasörünün dışında.")
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(root / "licenses", target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="dist")
    args = parser.parse_args()
    if (
        sys.platform != "win32"
        or struct.calcsize("P") != 8
        or not (3, 12) <= sys.version_info < (3, 14)
    ):
        raise SystemExit("Windows paketi Windows üzerinde, Python 3.12 x64 ile hazırlanmalıdır.")
    root = Path(__file__).resolve().parents[1]
    output = Path(args.output_dir).resolve()
    for name in ("app.ico", "version.txt"):
        if not (root / "assets" / name).is_file():
            raise SystemExit(f"Paket kaynağı bulunamadı: assets/{name}")
    subprocess.run(build_command(root, output), cwd=root, check=True)
    subprocess.run(
        [
            sys.executable,
            str(root / "scripts" / "collect_licenses.py"),
            "--runtime-dir",
            str(output / "NEUCompanion"),
        ],
        cwd=root,
        check=True,
    )
    copy_package_files(root, output)
    print(f"Hazır: {output / 'NEUCompanion' / 'NEUCompanion.exe'}")


if __name__ == "__main__":
    main()
