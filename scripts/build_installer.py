"""Paketlenmiş Windows uygulamasından kullanıcıya özel kurulum dosyası üretir."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from companion.updates import INSTALLER_LIMIT, UpdateError, checked_url, version_parts


def find_compiler(selected=None):
    candidates = [selected, os.environ.get("INNO_SETUP_COMPILER"), shutil.which("ISCC.exe")]
    for folder in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(folder):
            for version in (7, 6):
                candidates.append(
                    str(Path(os.environ[folder]) / f"Inno Setup {version}" / "ISCC.exe")
                )
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()
    raise SystemExit("Inno Setup bulunamadı. --compiler ile ISCC.exe yolunu belirtin.")


def check_runtime(runtime, version):
    executable = runtime / "NEUCompanion.exe"
    if not executable.is_file() or not (runtime / "_internal").is_dir():
        raise SystemExit("Önce scripts/build_windows.py ile Windows paketini oluşturun.")
    if not (runtime.parent / "THIRD_PARTY_NOTICES.txt").is_file():
        raise SystemExit("Windows paketinin lisans bilgileri eksik.")
    if not (runtime.parent / "licenses").is_dir():
        raise SystemExit("Windows paketinin licenses klasörü eksik.")
    result = subprocess.run(
        [str(executable), "--version"],
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode != 0 or result.stdout.strip() != version:
        raise SystemExit("Windows paketi ile kaynak kodun sürümü eşleşmiyor.")


def build_command(compiler, root, runtime, output, version):
    return [
        str(compiler),
        f"/DAppVersion={version}",
        f"/DRuntimeDir={runtime}",
        f"/DProjectDir={root}",
        f"/DOutputDir={output}",
        str(root / "scripts" / "windows" / "setup.iss"),
    ]


def write_manifest(installer, version, url=None):
    if url is None:
        return None
    checked_url(url)
    version_parts(version)
    size = installer.stat().st_size
    if not 2 <= size <= INSTALLER_LIMIT:
        raise SystemExit("Kurulum dosyasının boyutu güncelleme sınırının dışında.")
    with installer.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise SystemExit("Geçerli bir Windows kurulum dosyası bulunamadı.")
        stream.seek(0)
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    data = {"version": version, "url": url, "sha256": checksum, "size": size}
    target = installer.parent / "update.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path)
    parser.add_argument("--runtime-dir", type=Path, default=Path("../NEU-Windows/NEUCompanion"))
    parser.add_argument("--output-dir", type=Path, default=Path(".."))
    parser.add_argument("--download-url", help="Kurulum dosyasının yayınlanacağı HTTPS adresi")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Windows kurulum dosyası Windows üzerinde hazırlanmalıdır.")
    root = ROOT
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Sürüm numarası üç sayı içermelidir: örneğin 0.12.0.")
    if args.download_url is not None:
        try:
            checked_url(args.download_url)
        except UpdateError:
            raise SystemExit("İndirme adresi geçerli, herkese açık bir HTTPS adresi olmalıdır.")
    runtime = args.runtime_dir.resolve()
    output = args.output_dir.resolve()
    compiler = find_compiler(args.compiler)
    check_runtime(runtime, version)
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run(build_command(compiler, root, runtime, output, version), check=True)
    result = output / f"NEUCompanion-Setup-{version}.exe"
    if not result.is_file():
        raise SystemExit("Derleyici kurulum dosyasını oluşturmadı.")
    print(f"Hazır: {result}")
    manifest = write_manifest(result, version, args.download_url)
    if manifest:
        print(f"Güncelleme bilgisi: {manifest}")


if __name__ == "__main__":
    main()
