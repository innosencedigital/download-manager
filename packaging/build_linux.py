"""Builds the Linux app in dist: a .deb for Ubuntu and Debian, and an AppImage for the rest.

    python3 packaging/build_linux.py            both
    python3 packaging/build_linux.py deb        only the .deb, which is quick
    python3 packaging/build_linux.py appimage   only the AppImage

This has to run on Linux. The .deb needs dpkg-deb. It uses the system's own Python and browser
engine, so it is small and suits any processor. The AppImage needs mksquashfs (squashfs-tools).
It holds everything it needs, and suits the kind of processor and the age of Linux that built
it, or newer. Like build.sh, this uses the version in HAUL_VERSION, or the newest release you have.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import venv

from build_windows import newest_release

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD, DIST = os.path.join(ROOT, "build"), os.path.join(ROOT, "dist")
PACKAGING = os.path.join(ROOT, "packaging")
PYTHON = os.path.join(BUILD, "venv", "bin", "python")
# The small program at the start of every AppImage, which opens the rest of the file.
RUNTIME = "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-"
RUNTIME_SHA256 = {
    "x86_64": "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d",
    "aarch64": "00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444"}

CONTROL = """\
Package: download-manager
Version: %s
Architecture: all
Maintainer: Innosence Digital <43723846+manishaggarwalm@users.noreply.github.com>
Homepage: https://github.com/innosencedigital/download-manager
Section: net
Priority: optional
Installed-Size: %d
Depends: python3 (>= 3.9), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, gir1.2-ayatanaappindicator3-0.1, libglib2.0-bin, dbus, xdg-utils
Recommends: libnotify-bin
Description: Download files faster, and pause and resume them
 Splits files into parts to download faster, keeps your place when you pause,
 quit or lose your connection, and can take over downloads from your browser.
"""
# -I keeps out Python packages the person installed, which might not suit this app.
START = """\
#!/usr/bin/python3 -IB
import os
import sys

sys.path[:0] = ["/usr/lib/download-manager", "/usr/lib/download-manager/vendor"]
os.environ["PYWEBVIEW_GUI"] = "gtk"

from haul.__main__ import main

main()
"""
APPRUN = """\
#!/bin/sh
exec "$(dirname "$(readlink -f "$0")")/app/Download Manager" "$@"
"""


def run(*command, **more):
    subprocess.run(command, check=True, **more)


def fresh(*parts):
    path = os.path.join(BUILD, *parts)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def write(text, *parts, program=False):
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755 if program else 0o644)


def copy(source, *parts):
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, source), path)


def build_deb(version):
    root = fresh("deb")
    home, share = os.path.join(root, "usr/lib/download-manager"), os.path.join(root, "usr/share")
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(os.path.join(ROOT, "haul"), os.path.join(home, "haul"), ignore=skip)
    shutil.copytree(os.path.join(ROOT, "extension"), os.path.join(home, "extension"), ignore=skip)
    copy("build/build.json", home, "haul", "build.json")
    # Ubuntu's own pywebview is too old. This one is only Python, so it suits any processor.
    vendor = os.path.join(home, "vendor")
    run(PYTHON, "-m", "pip", "install", "--quiet", "--no-compile", "--target", vendor, "pywebview>=5,<7")
    for extra in ("bin", "webview/lib"):                # commands, and files for other systems
        shutil.rmtree(os.path.join(vendor, extra), ignore_errors=True)
    write(START, root, "usr/bin/download-manager", program=True)
    copy("packaging/download-manager.desktop", share, "applications/download-manager.desktop")
    copy("packaging/icon.svg", share, "icons/hicolor/scalable/apps/download-manager.svg")
    copy("extension/icon.png", share, "icons/hicolor/128x128/apps/download-manager.png")
    for folder, _, names in os.walk(root):              # whatever this computer's umask is
        os.chmod(folder, 0o755)
        for name in names:
            path = os.path.join(folder, name)
            os.chmod(path, 0o755 if path.startswith(os.path.join(root, "usr/bin")) else 0o644)
    size = sum(os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(root) for n in names)
    write(CONTROL % (version, size // 1024 + 1), root, "DEBIAN/control")
    out = os.path.join(DIST, "Download-Manager-%s.deb" % version)
    run("dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, out)
    print("Built", os.path.relpath(out, ROOT))


def build_appimage(version):
    machine = platform.machine()
    runtime = os.path.join(BUILD, "runtime-" + machine)
    if not os.path.exists(runtime):
        with urllib.request.urlopen(RUNTIME + machine, timeout=60) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != RUNTIME_SHA256[machine]:
            sys.exit("The AppImage runtime isn't the expected file, so it wasn't used.")
        with open(runtime, "wb") as f:
            f.write(data)
    run(PYTHON, "-m", "pip", "install", "--quiet", "-r", os.path.join(ROOT, "requirements.txt"),
        "PySide6>=6.8,<7", "QtPy", "pyinstaller>=6.10,<7")
    root = fresh("AppDir")
    frozen = os.path.join(BUILD, "frozen")
    log = subprocess.run(
        [PYTHON, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
         "--distpath", frozen, "--workpath", os.path.join(BUILD, "work"),
         os.path.join(PACKAGING, "Haul.spec")], env=dict(os.environ, HAUL_VERSION=version),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(log.stdout)
    if log.returncode:
        sys.exit("PyInstaller couldn't build the app.")
    # Without these the app would build, but not open. Others belong to parts it doesn't use.
    missing = sorted({m.group(1) for m in re.finditer(
        r"could not resolve '([^']+)', dependency of '[^']*(?:libQt6WebEngine|libQt6XcbQpa|libqxcb)",
        log.stdout)})
    if missing:
        sys.exit("Install the packages that have these, then build again: " + ", ".join(missing))
    os.rename(os.path.join(frozen, "Download Manager"), os.path.join(root, "app"))
    write(APPRUN, root, "AppRun", program=True)
    copy("packaging/download-manager.desktop", root, "download-manager.desktop")
    copy("extension/icon.png", root, "download-manager.png")
    copy("extension/icon.png", root, ".DirIcon")
    packed = os.path.join(BUILD, "app.squashfs")
    run("mksquashfs", root, packed, "-root-owned", "-noappend", "-comp", "zstd",
        "-Xcompression-level", "19", "-b", "1M", "-quiet", "-no-progress")
    out = os.path.join(DIST, "Download-Manager-%s-%s.AppImage" % (version, machine))
    with open(out, "wb") as f:
        for part in (runtime, packed):
            with open(part, "rb") as p:
                shutil.copyfileobj(p, f)
    os.chmod(out, 0o755)
    print("Built", os.path.relpath(out, ROOT))


def main(kinds):
    if not sys.platform.startswith("linux"):
        sys.exit("This has to run on Linux. On a Mac, use build.sh.")
    version = os.environ.get("HAUL_VERSION") or newest_release()
    os.makedirs(BUILD, exist_ok=True)
    os.makedirs(DIST, exist_ok=True)
    venv.create(os.path.join(BUILD, "venv"), clear=True, with_pip=True)
    # What Settings and the extension show. Only GitHub sets HAUL_RELEASED, the release time.
    at = os.environ.get("HAUL_RELEASED")
    with open(os.path.join(BUILD, "build.json"), "w") as f:
        json.dump({"version": version, "time": int(at or time.time()), "released": bool(at)}, f)
    for kind in kinds:
        {"deb": build_deb, "appimage": build_appimage}[kind](version)


if __name__ == "__main__":
    if not set(sys.argv[1:]) <= {"deb", "appimage"}:
        sys.exit(__doc__)
    main(sys.argv[1:] or ["deb", "appimage"])
