"""Local web server behind the app window and the browser extension.

It listens on 127.0.0.1 only. Every /api call needs the secret token, and the
Host header is checked, so web pages you visit can't control the app.
"""
import hmac
import json
import os
import socket
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import ABOUT
from .engine import LINUX, WINDOWS, Busy, Fatal, clean_url, probe

if WINDOWS:
    from . import windows
if LINUX:
    from . import linux

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/theme.js": ("theme.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/icon.png": ("icon.png", "image/png")}
MAX_BODY = 1024 * 1024
HANDOFF_HEADERS = ("Cookie", "Referer", "User-Agent")
# The interface and the extension are written for a Mac. On others, these are swapped.
WINDOWS_WORDS = ((b"This Mac", b"This PC"), (b"this Mac", b"this PC"),
                 (b"Keep Mac awake", b"Keep PC awake"), (b"Same as macOS", b"Same as Windows"),
                 (b"Show in Finder", b"Show in File Explorer"),
                 (b"Move file to Bin", b"Move file to Recycle Bin"))
LINUX_WORDS = ((b"This Mac", b"This computer"), (b"this Mac", b"this computer"),
               (b"Keep Mac awake", b"Keep computer awake"),
               (b"Same as macOS", b"Same as system"), (b"Show in Finder", b"Show in folder"),
               (b"Move file to Bin", b"Move file to Trash"))
WORDS = WINDOWS_WORDS if WINDOWS else LINUX_WORDS if LINUX else ()


def suit_system(page, words=WORDS):
    """Use the words of the system this is running on. Takes and returns bytes."""
    for mac, other in words:
        page = page.replace(mac, other)
    return page


def reveal(path):
    if WINDOWS:
        windows.reveal(path)
    if LINUX:
        linux.reveal(path)
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", "-R", path])


def open_file(path):
    if WINDOWS:
        try:
            os.startfile(path)
        except OSError as e:
            if e.winerror == 1155:
                raise Fatal("No app on this PC opens this kind of file. Install one, then "
                            "try again.")
            if e.winerror != 1223:                 # the person said no to a Windows question
                raise Fatal("Windows couldn't open the file: %s" % e.strerror)
    if LINUX and not linux.open_with_default(path):
        raise Fatal("No app on this computer opens this kind of file. Install one, then "
                    "try again.")
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", path])


def choose_folder(start):
    if WINDOWS:
        return windows.choose_folder(start, "Save downloads in")
    if LINUX:
        return linux.choose_folder(start)
    if sys.platform != "darwin":
        return None
    script = ('on run argv\nactivate\nreturn POSIX path of (choose folder with prompt '
              '"Save downloads in" default location (POSIX file (item 1 of argv)))\nend run')
    out = subprocess.run(["/usr/bin/osascript", "-e", script, start],
                         capture_output=True, text=True)
    return out.stdout.strip().rstrip("/") or None


def handoff(engine, body):
    """Take over a download from the browser, but only if we get the same file.

    The browser keeps its own copy paused until this returns, so on any doubt we
    refuse and the browser simply carries on.
    """
    headers = {k: str(v) for k, v in (body.get("headers") or {}).items()
               if k in HANDOFF_HEADERS and v}
    url = clean_url(body.get("url"))
    info = probe(url, headers, timeout=10)
    want, mime = body.get("size") or 0, (body.get("mime") or "").lower()
    if want > 0 and info["size"] is not None and info["size"] != want:
        raise Fatal("The server sent a different file.")
    if info["mime"] == "text/html" and mime != "text/html":
        raise Fatal("The server sent a web page instead of the file.")
    return engine.add(url, name=body.get("name"), headers=headers, probed=info)


def make_server(engine, token, port, extension_dir, show_window=lambda: None,
                on_theme=lambda theme: None):
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            if self.headers.get("Host") not in hosts:
                self.reply(403, {"error": "Forbidden"})
                return False
            sent = self.headers.get("X-Haul-Token") or ""
            if self.path.startswith("/api/") and not hmac.compare_digest(
                    sent.encode("utf-8", "replace"), token.encode()):
                self.reply(401, {"error": "Not authorised"})
                return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            parts = urllib.parse.urlsplit(self.path)
            if parts.path in STATIC:
                name, ctype = STATIC[parts.path]
                with open(os.path.join(WEB, name), "rb") as f:
                    page = f.read()
                if name == "index.html":
                    page = page.replace(b'data-choice="system"', b'data-choice="%s"'
                                        % engine.settings["theme"].encode())
                if name in ("index.html", "app.js"):
                    page = suit_system(page)
                return self.reply(200, page, ctype)
            if parts.path == "/api/state":
                return self.reply(200, dict(engine.state(), about=ABOUT))
            if parts.path == "/api/history":
                q = urllib.parse.parse_qs(parts.query).get("q", [""])[0]
                return self.reply(200, engine.history(q))
            if parts.path == "/api/ping":
                return self.reply(200, {"app": "haul"})
            self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.allowed():
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= MAX_BODY:
                    return self.reply(413, {"error": "Too much data"})
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("Expected an object")
                self.reply(200, self.act(self.path, body) or {"ok": True})
            except (Fatal, Busy) as e:
                self.reply(400, {"error": str(e), "from_zero": getattr(e, "from_zero", False)})
            except (ValueError, TypeError, OSError) as e:
                self.reply(400, {"error": str(e) or "Something went wrong."})

        def act(self, path, body):
            if path == "/api/add":
                urls = [u for u in (str(u).strip() for u in body.get("urls") or []) if u]
                if not urls:
                    raise Fatal("Paste a link first.")
                urls = [clean_url(u) for u in urls]          # all valid, or none added
                folder = body.get("folder") or None
                if folder and not os.path.isdir(os.path.expanduser(folder)):
                    raise Fatal("That folder doesn't exist: %s" % folder)
                return {"ids": [engine.add(
                    u, folder=folder, priority=body.get("priority", 1),
                    start_at=body.get("start_at"), connections=body.get("connections"))
                    for u in urls]}
            if path == "/api/handoff":
                return {"id": handoff(engine, body)}
            if path == "/api/settings":
                engine.update_settings(body)
                if "theme" in body:
                    on_theme(engine.settings["theme"])
                return None
            if path == "/api/pause_all":
                return engine.pause_all()
            if path == "/api/resume_all":
                return engine.resume_all()
            if path == "/api/history/clear":
                return engine.clear_history()
            if path == "/api/show":
                return show_window()
            if path == "/api/choose_folder":
                return {"folder": choose_folder(engine.settings["folder"])}
            if path == "/api/reveal_extension":
                # The folder itself, not a file in it: people drag it to Chrome.
                return reveal(extension_dir)
            bits = path.split("/")
            if len(bits) == 5 and bits[2] == "item":
                item_id, verb = bits[3], bits[4]
                simple = {"pause": engine.pause, "resume": engine.resume,
                          "restart": engine.restart, "stop": engine.stop,
                          "again": engine.again}
                if verb in simple:
                    simple[verb](item_id)
                    return None
                if verb == "delete":
                    return engine.delete(item_id, bin_file=bool(body.get("bin_file")))
                if verb == "retry_part":
                    return engine.retry_part(item_id, body.get("part", -1))
                if verb == "part":
                    flags = {k: bool(body[k]) for k in ("paused", "first") if k in body}
                    return engine.set_part(item_id, body.get("part", -1), **flags)
                if verb == "rename":
                    return engine.rename(item_id, body.get("name"))
                if verb == "replace_url":
                    return engine.replace_url(item_id, str(body.get("url") or ""),
                                              from_zero=body.get("from_zero") is True)
                if verb == "connections":
                    return engine.set_connections(item_id, body.get("value", 8))
                if verb == "priority":
                    return engine.set_priority(item_id, body.get("value", 1))
                if verb in ("reveal", "open"):
                    p = engine.get(item_id).get("path")
                    if not p or not os.path.exists(p):
                        raise Fatal("The file has been moved or deleted.")
                    return (reveal if verb == "reveal" else open_file)(p)
            raise Fatal("Unknown action.")

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        # On Windows this would let another program share the port and read what's sent to it.
        allow_reuse_address = not WINDOWS

        def server_bind(self):
            if WINDOWS:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    return Server(("127.0.0.1", port), Handler)
