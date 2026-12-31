"""Tries the built app the way a person would. Windows only, and it needs a desktop.

    py packaging\\check_windows.py dist\\Download-Manager-1.0-portable.exe FOLDER
    py packaging\\check_windows.py dist\\Download-Manager-1.0-setup.exe FOLDER

It opens the app, downloads a file, closes the window and brings it back, by opening the
app again and by clicking its icon. Then it quits from the icon's menu. Pictures of the
screen go in FOLDER, which must be new.

Given the installer, it installs the app first, ends it by installing again while its window
is closed, as an update would, and then uninstalls it. That would replace your own copy.
"""
import ctypes
import functools
import hashlib
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from ctypes import wintypes as w

PORT = 47999
SHOT = """
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.SystemInformation]::VirtualScreen
$i = New-Object System.Drawing.Bitmap $b.Width, $b.Height
[System.Drawing.Graphics]::FromImage($i).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$i.Save($env:SHOT)
"""


class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def copyfile(self, source, target):
        try:
            super().copyfile(source, target)
        except OSError:
            pass                                   # the app only wanted the first byte


def until(what, test, secs=60):
    print("Waiting:", what, flush=True)
    end = time.time() + secs
    while time.time() < end:
        try:
            found = test()
        except OSError:
            found = None
        if found:
            return found
        time.sleep(0.25)
    sys.exit("Failed: " + what)


def run_setup(path, folder, name):
    log = os.path.join(folder, name + ".log")
    done = subprocess.run([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=" + log],
                          timeout=120)
    if done.returncode:
        with open(log, encoding="utf-8", errors="replace") as f:
            print(f.read()[-6000:])
        sys.exit("Failed: %s ended with code %d" % (name, done.returncode))


def main(exe, folder):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendMessageW.argtypes = user32.PostMessageW.argtypes = [
        w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    kind = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    folder = os.path.abspath(folder)
    data, saved, site = (os.path.join(folder, n) for n in ("data", "saved", "site"))
    for path in (data, saved, site):
        os.makedirs(path)
    env = dict(os.environ, HAUL_DATA=data, HAUL_PORT=str(PORT))
    setup, home = None, os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Download Manager")
    shortcut = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu",
                            "Programs", "Download Manager.lnk")
    if exe.endswith("-setup.exe"):
        setup, exe = os.path.abspath(exe), os.path.join(home, "Download Manager.exe")
        run_setup(setup, folder, "install")
        assert os.path.exists(exe) and os.path.exists(shortcut)

    def window(visible=True):
        found = []

        def look(hwnd, _):
            title = ctypes.create_unicode_buffer(200)
            user32.GetWindowTextW(hwnd, title, 200)
            if title.value.startswith("Download Manager ") and \
                    bool(user32.IsWindowVisible(hwnd)) == visible:
                found.append(hwnd)
            return True

        user32.EnumWindows(kind(look), 0)
        return found[0] if found else None

    def call(path, body=None):
        with open(os.path.join(data, "token")) as f:
            token = f.read().strip()
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (PORT, path), headers={"X-Haul-Token": token},
            data=None if body is None else json.dumps(body).encode())
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.read()

    def picture(name):
        time.sleep(4)                              # for the page to be drawn
        subprocess.run(["powershell", "-NoProfile", "-Command", SHOT], check=True,
                       env=dict(os.environ, SHOT=os.path.join(folder, name)))

    def close():
        """What the X button does. A bare WM_CLOSE is how Task Manager ends an app."""
        user32.PostMessageW(window(), 0x112, 0xF060, 0)             # WM_SYSCOMMAND, SC_CLOSE
        until("closing hides the window", lambda: not window() and window(visible=False))

    def icon(*messages):
        """Tell the notification-area icon about the mouse, as Windows would.

        Its messages go to a hidden window with no title that belongs to the app.
        """
        pid, one = w.DWORD(), w.DWORD()
        user32.GetWindowThreadProcessId(window() or window(visible=False), ctypes.byref(pid))

        def look(hwnd, _):
            name = ctypes.create_unicode_buffer(200)
            user32.GetClassNameW(hwnd, name, 200)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(one))
            if one.value == pid.value and name.value.startswith("WindowsForms10.") and \
                    not user32.GetWindowTextLengthW(hwnd):
                for message in messages:
                    user32.PostMessageW(hwnd, 0x800, 0, message)
            return True

        user32.EnumWindows(kind(look), 0)

    contents = os.urandom(5_000_000)
    with open(os.path.join(site, "file.bin"), "wb") as f:
        f.write(contents)
    web = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Site, directory=site))
    threading.Thread(target=web.serve_forever, daemon=True).start()

    app = subprocess.Popen([exe], env=env)
    try:
        page = until("the local server replies", lambda: call("/"), 120)
        assert b"This PC" in page and b"This Mac" not in page
        until("the window opens", window)

        call("/api/settings", {"folder": saved})
        call("/api/add", {"urls": ["http://127.0.0.1:%d/file.bin" % web.server_port]})
        until("a file downloads", lambda: json.loads(call("/api/history")))
        path = os.path.join(saved, "file.bin")
        with open(path, "rb") as f:
            assert hashlib.sha256(f.read()).digest() == hashlib.sha256(contents).digest()
        with open(path + ":Zone.Identifier") as f:
            assert "ZoneId=3" in f.read()
        picture("window.png")

        close()
        picture("closed.png")
        assert app.poll() is None and call("/api/state"), "closing the window must not quit"

        again = subprocess.Popen([exe], env=env)
        until("a second copy ends", lambda: again.poll() is not None)
        until("the window comes back", window)

        close()
        if setup:
            run_setup(setup, folder, "update")
        else:
            icon(0x201, 0x202)                                      # left button down, then up
            until("clicking the icon opens the window", window)
            icon(0x204, 0x205)                                      # the right button
            picture("menu.png")
            for key in (0x26, 0x0D):                                # up to the last line, Return
                user32.keybd_event(key, 0, 0, 0)
                user32.keybd_event(key, 0, 2, 0)
                time.sleep(0.5)
        until("the app ends by itself", lambda: app.poll() is not None)
        assert app.returncode == 0, "it ended with code %s" % app.returncode

        if setup:
            assert os.path.exists(exe), "the update must leave the app in place"
            run_setup(os.path.join(home, "unins000.exe"), folder, "uninstall")
            until("the app is removed", lambda: not os.path.exists(exe)
                  and not os.path.exists(shortcut))
            assert os.path.exists(os.path.join(data, "haul.db")), "settings must be kept"
        print("All good.")
    finally:
        if os.path.exists(os.path.join(data, "log.txt")):
            with open(os.path.join(data, "log.txt"), encoding="utf-8", errors="replace") as f:
                print("The app's own log:\n" + f.read())
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], capture_output=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
