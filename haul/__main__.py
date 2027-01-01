"""Start Download Manager: python3 -m haul [--browser] [--no-open]"""
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

from . import ABOUT, menubar
from .engine import LINUX, WINDOWS, Engine
from .server import WEB, make_server, suit_system

if WINDOWS:
    from . import windows
    from .tray import Tray
if LINUX:
    from . import linux
    from .linux_tray import Tray, toolkit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("HAUL_DATA") or (
    os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Haul") if WINDOWS
    else os.path.expanduser(
        "~/Library/Application Support/Haul" if sys.platform == "darwin" else "~/.haul"))
PORT = int(os.environ.get("HAUL_PORT", "47615"))
ICON = (os.path.join(ROOT, "packaging", "icon.ico") if WINDOWS       # not used on a Mac
        else os.path.join(ROOT, "extension", "icon.png"))
WEBVIEW2 = "https://developer.microsoft.com/microsoft-edge/webview2/"


def title(about):
    """The window's title. app.js gives the page the same one."""
    return "Download Manager " + (about["version"] or "(development copy)")


def load_token():
    path = os.path.join(DATA, "token")
    os.makedirs(DATA, mode=0o700, exist_ok=True)
    try:
        with open(path) as f:
            token = f.read().strip()
        if len(token) >= 32:
            return token
    except FileNotFoundError:
        pass
    token = secrets.token_urlsafe(32)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(token)
    return token


def write_extension(token):
    """Copy the browser extension out with the address, token and version filled in."""
    out = os.path.join(DATA, "extension")
    shutil.copytree(os.path.join(ROOT, "extension"), out, dirs_exist_ok=True)
    for name in ("manifest.json", "popup.js"):
        path = os.path.join(out, name)
        with open(path, "rb") as f:
            text = f.read()
        if suit_system(text) != text:
            with open(path, "wb") as f:
                f.write(suit_system(text))
    with open(os.path.join(out, "config.js"), "w") as f:
        f.write("const HAUL = %s;\n" % json.dumps(
            {"base": "http://127.0.0.1:%d" % PORT, "token": token, "about": ABOUT}))
    if ABOUT["version"]:
        path = os.path.join(out, "manifest.json")
        with open(path) as f:
            manifest = json.load(f)
        manifest["version"] = ABOUT["version"]
        with open(path, "w") as f:
            json.dump(manifest, f, indent=2)


def fail(message):
    """Packaged apps have no terminal, so show start-up errors in a dialog."""
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                        'display alert "Download Manager could not start" message (item 1 of argv)',
                        "-e", "end run", message])
    if WINDOWS and getattr(sys, "frozen", False):
        windows.alert("Download Manager could not start", message)
    if LINUX and not sys.stderr.isatty():        # opened from the app menu, not a terminal
        linux.alert("Download Manager could not start", message)
    sys.exit(message)


def notify(item):
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/osascript", "-e", "on run argv", "-e",
                          'display notification (item 1 of argv) with title "Download finished"',
                          "-e", "end run", item["name"]], stderr=subprocess.DEVNULL)
    if LINUX:
        linux.notify("Download finished", item["name"])


def port_is_free():
    """Windows takes two seconds to say that nothing is listening. This is quicker."""
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", PORT))
            return True
        except OSError:
            return False


def already_running(token):
    if WINDOWS:
        if port_is_free():
            return False
        windows.let_others_come_forward()
    req = urllib.request.Request("http://127.0.0.1:%d/api/show" % PORT, data=b"{}",
                                 headers={"X-Haul-Token": token})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=3):
            return True
    except OSError:
        return False


def brand_mac_app():
    """Show Download Manager's name and icon in the Dock instead of Python's."""
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle
        NSBundle.mainBundle().infoDictionary()["CFBundleName"] = "Download Manager"
        icon = NSImage.alloc().initWithContentsOfFile_(os.path.join(WEB, "icon.png"))
        NSApplication.sharedApplication().setApplicationIconImage_(icon)
    except Exception as e:                       # cosmetic only
        print("icon:", e, file=sys.stderr)


def accept_first_click():
    """Make buttons work on the first click when another app is in front.

    By default macOS uses that click only to bring the window forward, so a press
    on Resume after switching apps would appear to do nothing.
    """
    try:
        import objc
        from webview.platforms.cocoa import BrowserView

        def acceptsFirstMouse_(self, event):
            return True

        objc.classAddMethods(BrowserView.WebKitHost, [acceptsFirstMouse_])
    except Exception as e:                       # clicks still work, but need two
        print("first click:", e, file=sys.stderr)


def match_title_bar(theme):
    """Give the window's title bar and menus the chosen light or dark look."""
    def apply():
        try:
            from AppKit import NSAppearance, NSApplication
            name = {"light": "NSAppearanceNameAqua", "dark": "NSAppearanceNameDarkAqua"}.get(theme)
            NSApplication.sharedApplication().setAppearance_(
                NSAppearance.appearanceNamed_(name) if name else None)
        except Exception as e:                   # the page itself still changes
            print("appearance:", e, file=sys.stderr)

    if threading.current_thread() is threading.main_thread():
        apply()
    else:
        try:
            from PyObjCTools import AppHelper
            AppHelper.callAfter(apply)           # AppKit only works on the main thread
        except ImportError:
            pass


def stay_responsive():
    """Stop macOS slowing Download Manager down while its window is in the background."""
    try:
        from Foundation import NSActivityUserInitiatedAllowingIdleSystemSleep, NSProcessInfo
        return NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            NSActivityUserInitiatedAllowingIdleSystemSleep, "Managing downloads")
    except Exception as e:
        print("background activity:", e, file=sys.stderr)


def check_webview():
    """Without WebView2, pywebview uses Internet Explorer, which can't show the interface."""
    from webview.platforms import winforms
    if winforms.renderer != "edgechromium":
        webbrowser.open(WEBVIEW2)
        fail("Download Manager needs Microsoft Edge WebView2 to show its window. Install the "
             "Evergreen version from the page that has opened in your browser, then open "
             "Download Manager again.")


def main():
    token = load_token()
    url = "http://127.0.0.1:%d/#%s" % (PORT, token)
    if already_running(token):
        if "--browser" in sys.argv:
            webbrowser.open(url)
        return
    if WINDOWS:
        windows.mark_open()
        if sys.stderr is None:                   # the built app has no console to show problems
            sys.stdout = sys.stderr = open(os.path.join(DATA, "log.txt"), "w", buffering=1,
                                           encoding="utf-8")
    if LINUX:
        webbrowser.register("desktop", None, linux.Browser(), preferred=True)
    window, tray = [], []

    def show():
        if tray:
            tray[0].show()
        elif window:
            window[0].restore()
            window[0].show()

    def on_theme(theme):
        if window and sys.platform == "darwin":
            match_title_bar(theme)
        if tray:
            tray[0].theme(theme)

    def finished(item):
        notify(item)
        if tray and WINDOWS:
            tray[0].notify("Download finished", item["name"])

    engine = Engine(DATA, on_complete=finished, start=False)
    try:
        server = make_server(engine, token, PORT, os.path.join(DATA, "extension"), show, on_theme)
    except OSError:
        fail("Another program is using port %d, which Download Manager needs. Quit that program, "
             "then open Download Manager again." % PORT)
    write_extension(token)
    engine.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    try:
        webview = None
        if "--browser" not in sys.argv:
            try:
                import webview
            except ImportError:
                print("pywebview isn't installed, so Download Manager is opening in your browser.")
        gui = toolkit() if webview and LINUX else None
        if webview and LINUX and not gui:
            webview = None
            print("Neither GTK nor Qt is installed, so Download Manager is opening in your browser.")
        if webview:
            if sys.platform == "darwin":
                brand_mac_app()
                accept_first_click()
                match_title_bar(engine.settings["theme"])
                activity = stay_responsive()     # noqa: F841 (lasts while referenced)
                icon = menubar.add(engine, show)   # noqa: F841 (same)
            if WINDOWS:
                check_webview()
            window.append(webview.create_window(title(ABOUT), url, width=960, height=680,
                                                min_size=(560, 420)))
            if WINDOWS:
                tray.append(Tray(engine, window[0], ICON))
                window[0].events.loaded += tray[0].allow_paste
                webview.start(icon=ICON)
            elif LINUX:
                linux.window = window[0]
                tray.append(Tray(engine, window[0], ICON))
                webview.start(gui=gui, icon=ICON)
            else:
                webview.start()
        else:
            print("Download Manager is running. Press Ctrl+C to quit.")
            if "--no-open" not in sys.argv:
                webbrowser.open(url)
            while True:                          # Windows ignores Ctrl+C during a longer wait
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        engine.close()
        server.shutdown()
    if LINUX:
        # If the window closed while its page was loading, a thread of pywebview's waits for that
        # page forever and would keep the app running unseen. Everything is saved by now.
        os._exit(0)


if __name__ == "__main__":
    main()
