"""Tries the built app the way a person would. Linux only.

    dbus-run-session xvfb-run -a -s "-screen 0 1280x900x24" \\
        /usr/bin/python3 packaging/check_linux.py COMMAND FOLDER

COMMAND opens the app: dist/Download-Manager-1.0-x86_64.AppImage, or download-manager once the
.deb is installed. It opens the app, downloads a file, closes the window and brings it back, by
opening the app again and from its icon's menu. Then it quits from that menu. Last, it checks
that closing the window quits if the desktop shows no icons. Pictures of the screen go in FOLDER,
which must be new. This plays the part of the desktop that shows icons, so don't run it in a
real one. It needs openbox, xdotool, wmctrl, ImageMagick and python3-gi.
"""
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

from gi.repository import Gio, GLib

PORT = 47999
WATCHER = """<node><interface name="org.kde.StatusNotifierWatcher">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<property name="RegisteredStatusNotifierItems" type="as" access="read"/>
<property name="ProtocolVersion" type="i" access="read"/>
<signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
<signal name="StatusNotifierHostRegistered"/></interface></node>"""


class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def copyfile(self, source, target):
        try:
            super().copyfile(source, target)
        except OSError:
            pass                                   # the app only wanted the first byte


class Icons:
    """The desktop's side of icons beside the clock, so this can use one without a real desktop."""

    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.found = []                            # (sender, path) of each icon
        self.bus.register_object(
            "/StatusNotifierWatcher", Gio.DBusNodeInfo.new_for_xml(WATCHER).interfaces[0],
            self.called, self.read, None)
        self.name = Gio.bus_own_name_on_connection(
            self.bus, "org.kde.StatusNotifierWatcher", Gio.BusNameOwnerFlags.NONE, None, None)
        threading.Thread(target=GLib.MainLoop().run, daemon=True).start()

    def called(self, bus, sender, path, interface, method, args, reply):
        if method == "RegisterStatusNotifierItem":
            name = args.unpack()[0]                # either a path, or the name of a connection
            self.found.append((sender, name) if name.startswith("/") else (name, "/StatusNotifierItem"))
        reply.return_value(None)

    def read(self, bus, sender, path, interface, name):
        return {"IsStatusNotifierHostRegistered": GLib.Variant("b", True),
                "RegisteredStatusNotifierItems": GLib.Variant("as", []),
                "ProtocolVersion": GLib.Variant("i", 0)}[name]

    def ask(self, path, interface, method, args):
        return self.bus.call_sync(self.found[-1][0], path, interface, method, args, None,
                                  Gio.DBusCallFlags.NONE, 5000, None).unpack()

    def menu(self):
        """{label: number} for each line that shows."""
        self.path = self.ask(self.found[-1][1], "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", ("org.kde.StatusNotifierItem", "Menu")))[0]
        self.ask(self.path, "com.canonical.dbusmenu", "AboutToShow", GLib.Variant("(i)", (0,)))
        layout = self.ask(self.path, "com.canonical.dbusmenu", "GetLayout",
                          GLib.Variant("(iias)", (0, -1, [])))[1]
        return {props["label"].replace("_", ""): number for number, props, _ in layout[2]
                if props.get("label") and props.get("visible", True)}

    def choose(self, label):
        self.ask(self.path, "com.canonical.dbusmenu", "Event",
                 GLib.Variant("(isvu)", (self.menu()[label], "clicked", GLib.Variant("i", 0), 0)))

    def stop(self):
        Gio.bus_unown_name(self.name)


def until(what, test, secs=60):
    print("Waiting:", what, flush=True)
    end = time.time() + secs
    while time.time() < end:
        try:
            found = test()
        except (OSError, GLib.Error):
            found = None
        if found:
            return found
        time.sleep(0.25)
    sys.exit("Failed: " + what)


def window():
    out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Download Manager "],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.split()
    return out[-1] if out else None


def main(command, folder):
    folder = os.path.abspath(folder)
    data, saved, site = (os.path.join(folder, n) for n in ("data", "saved", "site"))
    for path in (data, saved, site):
        os.makedirs(path)
    env = dict(os.environ, HAUL_DATA=data, HAUL_PORT=str(PORT))

    def call(path, body=None):
        with open(os.path.join(data, "token")) as f:
            token = f.read().strip()
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (PORT, path), headers={"X-Haul-Token": token},
            data=None if body is None else json.dumps(body).encode())
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.read()

    def colours(path):
        out = subprocess.run(["identify", "-format", "%k", path], check=True,
                             stdout=subprocess.PIPE, text=True).stdout
        return int(out)

    def picture(name, whole=False):
        """The window can take a while to draw its page, so wait for more than a blank one."""
        path = os.path.join(folder, name)

        def take():
            subprocess.run(["import", "-window", "root" if whole else window() or "root", path],
                           check=True)
            return whole or colours(path) > 100
        until("a picture of " + name, take, 30)

    def close():
        """What the X button does."""
        subprocess.run(["wmctrl", "-i", "-c", window()], check=True)

    contents = os.urandom(5_000_000)
    with open(os.path.join(site, "file.bin"), "wb") as f:
        f.write(contents)
    web = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Site, directory=site))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    icons = Icons()
    desk = subprocess.Popen(["openbox"], stderr=subprocess.DEVNULL)

    app = subprocess.Popen([command], env=env)
    try:
        page = until("the local server replies", lambda: call("/"))
        assert b"This computer" in page and b"This Mac" not in page
        until("the window opens", window)
        until("its icon appears", lambda: icons.found)

        call("/api/settings", {"folder": saved})
        call("/api/add", {"urls": ["http://127.0.0.1:%d/file.bin" % web.server_port]})
        until("a file downloads", lambda: json.loads(call("/api/history")))
        with open(os.path.join(saved, "file.bin"), "rb") as f:
            assert hashlib.sha256(f.read()).digest() == hashlib.sha256(contents).digest()
        call("/api/settings", {"theme": "light"})
        picture("light.png")
        call("/api/settings", {"theme": "dark"})
        time.sleep(1)
        picture("dark.png")

        close()
        until("closing hides the window", lambda: not window())
        time.sleep(2)
        assert app.poll() is None and call("/api/state"), "closing the window must not quit"

        again = subprocess.Popen([command], env=env)
        until("a second copy ends", lambda: again.poll() is not None)
        until("the window comes back", window)
        picture("back.png")

        close()
        until("closing hides it again", lambda: not window())
        lines = icons.menu()
        assert "Nothing downloading" in lines, lines
        icons.choose("Open Download Manager")
        until("the icon's menu opens the window", window)
        icons.choose("Quit Download Manager")
        until("the app quits from the menu", lambda: app.poll() is not None)
        assert app.returncode == 0, "it ended with code %s" % app.returncode

        icons.stop()
        app = subprocess.Popen([command], env=env)
        until("it opens without a place for icons", window)
        picture("no-icon.png")
        close()
        until("closing the window quits", lambda: app.poll() is not None)
        assert app.returncode == 0, "it ended with code %s" % app.returncode

        app = subprocess.Popen([command], env=env)
        until("it opens once more", window)
        call("/api/state")
        app.terminate()
        until("it ends when the computer shuts down", lambda: app.poll() is not None, 15)
        until("nothing is left running", lambda: not subprocess.run(
            ["pgrep", "-f", "QtWebEngineProcess|WebKitWebProcess"], stdout=subprocess.PIPE).stdout, 15)
        print("All good.")
    except BaseException:
        subprocess.run(["import", "-window", "root", os.path.join(folder, "failed.png")])
        raise
    finally:
        if app.poll() is None:
            app.kill()
        desk.kill()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
