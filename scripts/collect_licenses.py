"""Collect notices from the installed desktop runtime without network access."""

import argparse
import ast
import gzip
from importlib import metadata
from pathlib import Path
import re
import shutil
import sys

from packaging.requirements import Requirement


ROOT = Path(__file__).resolve().parents[1]
LICENSES = ROOT / "licenses"
RUNTIME_PACKAGES = ("flet", "flet-desktop", "winotify", "tzdata")


def package_key(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_packages():
    """Follow normal requirements; optional web/CLI extras are not selected."""
    pending = list(RUNTIME_PACKAGES)
    packages = {}
    while pending:
        name = pending.pop(0)
        key = package_key(name)
        if key in packages:
            continue
        distribution = metadata.distribution(name)
        packages[key] = distribution
        for value in distribution.requires or []:
            requirement = Requirement(value)
            if not requirement.marker or requirement.marker.evaluate({"extra": ""}):
                pending.append(requirement.name)
    return packages


def bundled_packages(analysis_path):
    """Include otherwise optional libraries if the Windows archive contains them."""
    if not analysis_path.is_file():
        return {}
    archive = ast.literal_eval(analysis_path.read_text(encoding="utf-8"))
    module_names = set()
    for section in archive:
        if isinstance(section, list):
            for entry in section:
                if isinstance(entry, tuple) and len(entry) == 3 and entry[2] == "PYMODULE":
                    module_names.add(entry[0].split(".")[0])
    packages = {}
    owners = metadata.packages_distributions()
    for module in sorted(module_names):
        for name in owners.get(module, []):
            distribution = metadata.distribution(name)
            packages[package_key(name)] = distribution
    return packages


def copy_package_notices(distribution, destination):
    copied = []
    for relative in distribution.files or []:
        if not re.match(r"^(licen[cs]e|copying|notice|copyright)", relative.name, re.I):
            continue
        original = Path(distribution.locate_file(relative))
        if not original.is_file():
            continue
        # Keep nested license filenames distinct, but omit machine-specific paths.
        parts = relative.parts
        if parts and parts[0].endswith(".dist-info"):
            parts = parts[1:]
        target = destination.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
        copied.append(target.relative_to(ROOT).as_posix())
    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir", type=Path)
    args = parser.parse_args()

    generated = LICENSES / "packages"
    if generated.is_dir():
        # Only rebuild this script's own output, keeping upstream texts intact.
        if generated.resolve().parent != LICENSES.resolve():
            raise SystemExit("Invalid generated-license directory")
        shutil.rmtree(generated)
    packages = runtime_packages()
    analysis = ROOT / "build" / "pyinstaller" / "NEUCompanion" / "Analysis-00.toc"
    packages.update(bundled_packages(analysis))
    # The executable embeds PyInstaller's bootloader and loader runtime.
    packages["pyinstaller"] = metadata.distribution("pyinstaller")
    lines = [
        "NEU Companion - Third-party notices",
        "===================================",
        "",
        "These licenses apply to the named third-party components only.",
        "They do not assign a license to the NEU Companion application source.",
        "Unmodified license texts and copyright notices are in licenses/.",
        "",
        "Desktop runtime packages (installed build versions):",
        "",
    ]
    missing = []
    for key, distribution in sorted(packages.items()):
        name = distribution.metadata["Name"]
        version = distribution.version
        destination = LICENSES / "packages" / f"{key}-{version}"
        copied = copy_package_notices(distribution, destination)
        license_name = distribution.metadata.get("License-Expression")
        if not license_name:
            license_name = distribution.metadata.get("License", "See license files")
        license_name = license_name.splitlines()[0]
        lines.append(f"- {name} {version}: {license_name}")
        if key in {"flet", "flet-desktop"}:
            license_file = LICENSES / "upstream" / f"flet-{version}" / "LICENSE.txt"
            if license_file.is_file():
                copied.append(license_file.relative_to(ROOT).as_posix())
        if not copied:
            missing.append(f"{name} {version}")
        for path in copied:
            lines.append(f"  {path}")

    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    python_destination = LICENSES / "python" / "LICENSE.txt"
    python_destination.parent.mkdir(parents=True, exist_ok=True)
    if python_license.is_file():
        shutil.copyfile(python_license, python_destination)
    else:
        missing.append("CPython LICENSE.txt")

    desktop = metadata.distribution("flet-desktop")
    notices_relative = "flet_desktop/app/flet/data/flutter_assets/NOTICES.Z"
    notices = Path(desktop.locate_file(notices_relative))
    if args.runtime_dir:
        notices = args.runtime_dir / "_internal" / notices_relative
    if not notices.is_file():
        missing.append("Flutter NOTICES.Z")
    else:
        flutter_dir = LICENSES / "flutter"
        flutter_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(notices, flutter_dir / "NOTICES.Z")
        (flutter_dir / "NOTICES.txt").write_bytes(gzip.decompress(notices.read_bytes()))

    lines.extend([
        "",
        f"CPython {sys.version.split()[0]}: licenses/python/LICENSE.txt",
        "Python runtime incorporated-software notices: licenses/upstream/cpython-3.12.14/",
        "Native OpenSSL, Expat, libffi and SQLite notices: licenses/upstream/",
        "Microsoft runtime terms supplied with Python are in licenses/python/LICENSE.txt.",
        "Flutter/Dart and bundled plugin notices: licenses/flutter/NOTICES.txt",
        "The original compressed Flutter notice is also preserved as NOTICES.Z.",
        "The PyInstaller notice includes the bootloader exception and runtime-hook terms.",
        "",
        "Certifi's unmodified certificate source is included in the Windows runtime at",
        "NEUCompanion/_internal/certifi/cacert.pem. Its MPL-2.0 license is in",
        "licenses/upstream/mozilla/MPL-2.0.txt; the package's attribution is retained above.",
        "",
        "Supplemental upstream license source URLs: licenses/upstream/SOURCES.txt",
        "",
    ])
    if missing:
        raise SystemExit("Missing license material: " + ", ".join(missing))
    (ROOT / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"Notices collected for {len(packages)} packages, CPython and Flutter.")


if __name__ == "__main__":
    main()
