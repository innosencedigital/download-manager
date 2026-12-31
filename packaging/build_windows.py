"""Builds the Windows app in dist: an installer, and one .exe that needs no installing.

    py packaging\\build_windows.py

This has to run on Windows. The installer needs Inno Setup 6 (https://jrsoftware.org), and
is left out if you don't have it. Like build.sh, it uses the version in HAUL_VERSION, or the newest release you have.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import venv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newest_release():
    try:
        out = subprocess.run(["git", "describe", "--tags", "--match", "v*", "--abbrev=0"],
                             cwd=ROOT, capture_output=True, text=True).stdout
    except FileNotFoundError:
        out = ""
    return out.strip().lstrip("v") or "1.0"


def inno_setup():
    folders = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles")]
    folders += [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")]
    found = [os.path.join(f, "Inno Setup 6", "ISCC.exe") for f in folders if f]
    return shutil.which("ISCC") or next((p for p in found if os.path.exists(p)), None)


def main():
    if sys.platform != "win32":
        sys.exit("This has to run on Windows. On a Mac, use build.sh.")
    if sys.maxsize < 2 ** 32:
        sys.exit("This needs the 64-bit version of Python: https://www.python.org/downloads/windows/")
    version = os.environ.get("HAUL_VERSION") or newest_release()
    build = os.path.join(ROOT, "build")
    env = os.path.join(build, "venv")
    python = os.path.join(env, "Scripts", "python.exe")
    os.makedirs(build, exist_ok=True)

    venv.create(env, clear=True, with_pip=True)
    subprocess.run([python, "-m", "pip", "install", "--quiet", "-r",
                    os.path.join(ROOT, "requirements.txt"), "pyinstaller>=6.10,<7"], check=True)

    # What Settings and the extension show. Only GitHub sets HAUL_RELEASED, the release time.
    at = os.environ.get("HAUL_RELEASED")
    with open(os.path.join(build, "build.json"), "w") as f:
        json.dump({"version": version, "time": int(at or time.time()), "released": bool(at)}, f)

    subprocess.run([python, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--distpath", os.path.join(ROOT, "dist"), "--workpath",
                    os.path.join(build, "work"), os.path.join(ROOT, "packaging", "Haul.spec")],
                   check=True, env=dict(os.environ, HAUL_VERSION=version))
    print("Built dist\\Download-Manager-%s-portable.exe" % version)

    if not inno_setup():
        print("Inno Setup 6 isn't here, so there is no installer.")
        return
    subprocess.run([inno_setup(), "/Qp", os.path.join(ROOT, "packaging", "installer.iss")],
                   check=True, env=dict(os.environ, HAUL_VERSION=version))
    print("Built dist\\Download-Manager-%s-setup.exe" % version)


if __name__ == "__main__":
    main()
