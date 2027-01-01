"""What Linux needs done differently, using only the standard library and common desktop tools.

Only imported on Linux. macOS and Windows equivalents are beside the calls to these.
"""
import html
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

BUNDLE = getattr(sys, "_MEIPASS", None)                 # where the AppImage's own files are
BEFORE = dict(os.environ)                               # before Qt's settings are added
window = None                                           # the app's window, for its folder dialog


def outside():
    """The environment for other programs. The AppImage's own libraries would break them."""
    env = dict(BEFORE)
    if BUNDLE:
        before = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env = {k: v for k, v in env.items()
               if BUNDLE not in v and k not in ("APPDIR", "APPIMAGE", "ARGV0", "OWD")}
        if before:
            env["LD_LIBRARY_PATH"] = before
    return env


def run(*command, timeout=15):
    """Run a desktop tool. Its exit code, or None if it is missing or still busy."""
    try:
        return subprocess.run(command, env=outside(), timeout=timeout, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def start(*command):
    try:
        return subprocess.Popen(command, env=outside(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
    except FileNotFoundError:
        return None


# ---------------------------------------------------------------- files

def downloads_folder():
    """Wherever the desktop keeps Downloads, as its name is translated and it can be moved."""
    home = os.path.expanduser("~")
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    try:
        with open(os.path.join(config, "user-dirs.dirs"), encoding="utf-8") as f:
            found = re.search(r'^\s*XDG_DOWNLOAD_DIR="(.+)"\s*$', f.read(), re.M)
    except (OSError, UnicodeDecodeError):
        found = None
    if found:
        path = re.sub(r"\\(.)", r"\1", found.group(1).replace("$HOME", home, 1)).rstrip("/")
        if os.path.isabs(path) and path != home.rstrip("/"):    # home means there isn't one
            return path
    return os.path.join(home, "Downloads")


def trash(path):
    """Move a file to the Trash. Whether it went. It is never deleted for good instead."""
    return run("gio", "trash", "--", path, timeout=120) == 0


# ---------------------------------------------------------------- the desktop

def reveal(path):
    """Open the file manager with this file or folder selected, or else the folder it is in."""
    link = "file://" + urllib.parse.quote(path)         # no commas left, which would split it
    if run("dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
           "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
           "array:string:" + link, "string:") != 0:
        start("xdg-open", os.path.dirname(path))


def open_with_default(path):
    """Open a file or web address. False if no app opens it."""
    opening = start("xdg-open", path)
    try:
        # Some desktops keep xdg-open running for as long as the app it opened.
        return opening is not None and opening.wait(3) == 0
    except subprocess.TimeoutExpired:
        return True


class Browser:
    """Opens links from the window, through Python's webbrowser."""

    def open(self, url, new=0, autoraise=True):
        return open_with_default(url)


def choose_folder(start_in):
    """Ask for a folder. None if the person cancels, or there is no window to ask from."""
    if not window:
        return None
    import webview
    chosen = window.create_file_dialog(webview.FileDialog.FOLDER, directory=start_in)
    return (chosen[0] or None) if chosen else None


def keep_awake():
    """Stop the computer going to sleep until this is ended, or the app ends."""
    wait = ("tail", "--pid=%d" % os.getpid(), "-f", "/dev/null")
    if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "") and shutil.which("gnome-session-inhibit"):
        return start("gnome-session-inhibit", "--inhibit", "suspend", "--app-id",
                     "download-manager", "--reason", "Downloading files", *wait)
    return start("systemd-inhibit", "--what=sleep", "--who=Download Manager",
                 "--why=Downloading files", *wait)


def notify(title, text):
    # Desktops read the text as HTML, and file names can contain anything.
    start("notify-send", "--app-name=Download Manager", "--icon=download-manager", "--",
          title, html.escape(text, quote=False))


def alert(title, message):
    for command in (("zenity", "--error", "--no-markup", "--title=" + title, "--text=" + message),
                    ("kdialog", "--title", title, "--error", message)):
        if run(*command, timeout=None) is not None:
            return
    notify(title, message)


def sandbox_works():
    """Whether this Linux lets apps make the sandbox that the AppImage's browser engine uses.

    Ubuntu 24.04 and later don't, unless the app is installed. The engine would then refuse to
    start. The window only ever shows Download Manager's own page, so it can go without.
    """
    for name, off in (("kernel/apparmor_restrict_unprivileged_userns", "1"),
                      ("kernel/unprivileged_userns_clone", "0"), ("user/max_user_namespaces", "0")):
        try:
            with open("/proc/sys/" + name) as f:
                if f.read().strip() == off:
                    return False
        except OSError:
            pass                                        # this Linux doesn't have that setting
    return os.geteuid() != 0
