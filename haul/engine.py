"""Download engine: queue, multi-part transfers, pause/resume and history.

Each running download has a Runner. The Runner owns a list of segments
[start, pos, end) and a few worker threads. A worker takes a free segment, or
splits the largest one still in progress, so every connection stays busy until
the file is finished. Positions are saved to SQLite once a second, which is what
lets a download continue after a quit, crash or dropped connection.
"""
import collections
import errno
import http.client
import json
import os
import re
import shutil
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from email.message import Message

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")
if WINDOWS:
    from . import windows
if LINUX:
    from . import linux

CHUNK = 128 * 1024
MIN_SPLIT = 1024 * 1024        # never split a remainder smaller than this
TIMEOUT = 30                   # seconds without data before reconnecting
GIVE_UP_AFTER = 45             # seconds without progress before freeing the slot
MAX_AUTO_RETRIES = 10
PART_SUFFIX = ".haulpart"
SAMPLE = 64 * 1024             # saved bytes compared before trusting a new link
USER_AGENT = ("Mozilla/5.0 (%s) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/140.0.0.0 Safari/537.36" % (
                  "Windows NT 10.0; Win64; x64" if WINDOWS else "X11; Linux x86_64" if LINUX
                  else "Macintosh; Intel Mac OS X 10_15_7"))

DEFAULTS = {
    "folder": (windows.downloads_folder() if WINDOWS else linux.downloads_folder() if LINUX
               else os.path.expanduser("~/Downloads")),
    "max_parallel": 3,
    "connections": 8,
    "speed_limit_kb": 0,
    "theme": "system",
    "keep_awake": True,
}
THEMES = ("system", "light", "dark")
LIMITS = {"max_parallel": (1, 10), "connections": (1, 16),
          "speed_limit_kb": (0, 10_000_000)}

UNFINISHED = ("queued", "downloading", "paused", "stopped", "error")


class Fatal(Exception):
    """An error that retrying will not fix."""


class Busy(Exception):
    """The server is refusing extra connections for now."""


# ---------------------------------------------------------------- HTTP helpers

class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if new.scheme not in ("http", "https"):
            raise Fatal("The link redirects to an address that isn't a web page.")
        out = super().redirect_request(req, fp, code, msg, headers, newurl)
        # Never hand one site's cookies to another, or send them unencrypted.
        if out and (old.netloc != new.netloc or old.scheme != new.scheme):
            for h in ("Cookie", "Authorization", "Referer"):
                out.remove_header(h)
        return out


def _ssl_context():
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return ctx


_opener = urllib.request.build_opener(
    _Redirects(), urllib.request.HTTPSHandler(context=_ssl_context()))


def clean_url(url):
    url = (url or "").strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise Fatal("That isn't a web link. It should start with http:// or https://")
    netloc = parts.netloc
    if not netloc.isascii():
        netloc = netloc.encode("idna").decode("ascii")
    safe = "%/:=&?~#+!$,;'@()*[]"
    return urllib.parse.urlunsplit((
        parts.scheme.lower(), netloc, urllib.parse.quote(parts.path, safe=safe),
        urllib.parse.quote(parts.query, safe=safe), ""))


def open_url(url, headers=None, byte_range=None, validator=None, timeout=TIMEOUT):
    h = {"User-Agent": USER_AGENT, "Accept": "*/*", "Accept-Encoding": "identity"}
    for k, v in (headers or {}).items():
        if v and "\n" not in v and "\r" not in v:
            h[k] = v
    if byte_range:
        h["Range"] = "bytes=%s" % byte_range
        if validator:
            h["If-Range"] = validator
    try:
        return _opener.open(urllib.request.Request(url, headers=h), timeout=timeout)
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        if code in (408, 425, 429) or code in (500, 502, 503, 504):
            raise Busy("The server is busy (error %d)." % code)
        err = Fatal({
            401: "The server wants you to sign in (error 401).",
            403: "The server refused this link (error 403). It may have expired.",
            404: "The file isn't there any more (error 404).",
            410: "The file isn't there any more (error 410).",
            416: "RANGE",
        }.get(code, "The server returned error %d." % code))
        err.link = code in (401, 403, 410)         # a new link may be all it needs
        raise err


SIGN_IN = re.compile(r"//(accounts|login|signin|auth|sso)\.|/(sign|log)[-_]?in\b", re.I)


def web_page_error(url, resp):
    """What to say if a link opened a web page in place of the file."""
    page = ("a sign-in page" if resp.geturl() != url and SIGN_IN.search(resp.geturl().split("?")[0])
            else "a web page")
    err = Fatal("The link opens %s, not the file. It may have expired." % page)
    err.link = True
    err.sign_in = page == "a sign-in page"
    return err


def is_page(resp):
    return resp.headers.get_content_type() == "text/html"


def filename_from(resp_headers, url):
    name = None
    cd = resp_headers.get("Content-Disposition")
    if cd:
        try:                                  # raw UTF-8 names arrive as latin-1
            cd = cd.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        m = re.search(r"filename\*\s*=\s*([\w-]+)'[^']*'([^;]+)", cd, re.I)
        if m:
            try:
                name = urllib.parse.unquote(m.group(2).strip().strip('"'), m.group(1))
            except LookupError:
                pass
        if not name:
            msg = Message()
            msg["Content-Disposition"] = cd
            got = msg.get_param("filename", header="Content-Disposition")
            name = got if isinstance(got, str) else None
    if not name:
        path = urllib.parse.urlsplit(url).path
        name = urllib.parse.unquote(path.rstrip("/").rsplit("/", 1)[-1])
    return safe_name(name)


# Windows treats these as devices, not files, whatever ending they have.
RESERVED = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(COM|LPT)[0-9\u00b9\u00b2\u00b3]", re.I)


def safe_name(name, for_windows=WINDOWS):
    name = re.sub(r"[\x00-\x1f\x7f/\\:]", "_", name or "").strip().lstrip(".")
    if for_windows:
        name = re.sub(r'[<>"|?*]', "_", name).rstrip(". ")
    stem, ext = os.path.splitext(name)
    if len(ext.encode()) > 20:
        stem, ext = name, ""
    stem = stem.encode()[:200].decode("utf-8", "ignore").strip()
    name = (stem + ext) if stem else "download" + ext
    if for_windows:
        name = name.rstrip(". ")                       # Windows drops these without saying so
        if RESERVED.fullmatch(name.split(".")[0].rstrip()):
            name = "_" + name
    return name


def split_ext(name):
    stem, ext = os.path.splitext(name)
    return (stem[:-4], ".tar" + ext) if stem.endswith(".tar") else (stem, ext)


def probe(url, headers=None, timeout=TIMEOUT):
    """Ask for one byte to learn the size, name and whether parts are supported."""
    try:
        resp = open_url(url, headers, "0-0", timeout=timeout)
    except Fatal as e:
        if str(e) != "RANGE":
            raise
        resp = open_url(url, headers, timeout=timeout)   # empty files answer 416
    with resp:
        if is_page(resp):                  # Google Drive does this when a link expires
            err = web_page_error(url, resp)
            if err.sign_in:
                raise err
        h = resp.headers
        size, resumable = None, False
        if resp.status == 206:
            m = re.match(r"bytes\s+0-0/(\d+)", h.get("Content-Range", ""))
            if m:
                size, resumable = int(m.group(1)), True
        elif (h.get("Content-Length") or "").isdigit() and not h.get("Content-Encoding"):
            size = int(h["Content-Length"])
        etag = h.get("ETag")
        validator = etag if etag and not etag.startswith("W/") else h.get("Last-Modified")
        return {"size": size, "resumable": resumable, "validator": validator,
                "name": filename_from(h, resp.geturl()),
                "mime": h.get_content_type()}


# ---------------------------------------------------------------- files

def open_part(path):
    """Open an unfinished file for writing, so that it can be renamed while it is open."""
    if WINDOWS:
        return windows.open_part(path)
    return os.open(path, os.O_RDWR | os.O_CREAT, 0o644)


def write_at(fd, data, pos):
    """Call with Runner.lock held: without pwrite, the place to write is shared."""
    if hasattr(os, "pwrite"):
        return os.pwrite(fd, data, pos)
    os.lseek(fd, pos, os.SEEK_SET)
    return os.write(fd, data)


def move(old, new):
    if WINDOWS:
        windows.patiently(os.rename, old, new)
    else:
        os.rename(old, new)


def remove(path):
    if WINDOWS:
        try:
            windows.patiently(os.unlink, path)
        except PermissionError:
            raise Fatal("Another program is using %s. Close it there, then try again."
                        % os.path.basename(path))
    else:
        os.unlink(path)


# ---------------------------------------------------------------- speed limiter

class Limiter:
    """One shared allowance, so the limit covers all downloads together."""

    def __init__(self):
        self.lock = threading.Lock()
        self.rate = 0
        self.next = 0.0

    def chunk(self):
        return min(CHUNK, max(4096, self.rate // 40)) if self.rate else CHUNK

    def wait(self, n, stop):
        with self.lock:
            if not self.rate:
                return
            now = time.monotonic()
            self.next = max(now, self.next) + n / self.rate
            delay = self.next - now
        stop.wait(delay)


# ---------------------------------------------------------------- one download

def describe_part(n, start, pos, end, speed, error, state, paused=False, first=False):
    if paused:
        speed, state = 0, "paused"
    if end is not None and pos >= end:
        speed, error, state = 0, None, "done"
    return {"n": n, "start": start, "pos": pos, "end": end, "speed": speed,
            "error": error, "state": state, "first": first}


def rate(samples):
    """Bytes per second over a short run of (time, position) samples."""
    s = list(samples)
    if len(s) < 2 or s[-1][0] <= s[0][0]:
        return 0
    return max(0, (s[-1][1] - s[0][1]) / (s[-1][0] - s[0][0]))


RELEASE = object()                       # tells a part's worker to stop, with nowhere to go


class Segment:
    __slots__ = ("start", "pos", "end", "active", "error", "waiting", "samples",
                 "paused", "first", "handoff")

    def __init__(self, start, pos, end):
        self.start, self.pos, self.end, self.active = start, pos, end, False
        self.error = None                # why the last attempt failed
        self.waiting = False             # a worker is about to try again
        self.samples = collections.deque(maxlen=12)
        self.paused = False              # held back by the person; nobody may take it
        self.first = False               # free connections go here before other parts
        self.handoff = None              # a part this one's worker should move to

    def finished(self):
        return self.end is not None and self.pos >= self.end

    def speed(self):
        return rate(self.samples) if self.active else 0

    def left(self):
        return float("inf") if self.end is None else self.end - self.pos


class Runner(threading.Thread):
    def __init__(self, engine, item):
        super().__init__(daemon=True, name="runner-" + item["id"])
        self.engine, self.item = engine, item
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.segments = [Segment(*s) for s in item.get("segments") or []]
        for n, s in enumerate(self.segments):
            s.paused = n in (item.get("paused_parts") or [])
            s.first = n in (item.get("first_parts") or [])
        self.limit = 1                   # connections this download may use
        self.fd = None
        self.error = None
        self.reason = ""
        self.last_progress = time.monotonic()
        self.samples = collections.deque(maxlen=12)
        self.workers = []
        self.kicks = 0                   # goes up when someone presses Retry
        self.closing = False

    # -- state read by the engine

    def snapshot(self):
        with self.lock:
            return [[s.start, s.pos, s.end] for s in self.segments]

    def live(self):
        with self.lock:
            return sum(s.active for s in self.segments)

    def speed(self):
        return rate(self.samples)

    def parts(self):
        """What each part of the file is doing, for the detailed view."""
        with self.lock:
            return [describe_part(n, s.start, s.pos, s.end, s.speed(), s.error,
                                  "active" if s.active else "retrying" if s.waiting
                                  else "failed" if s.error else "waiting", s.paused, s.first)
                    for n, s in enumerate(self.segments)]

    def flags(self):
        with self.lock:
            left = [(n, s) for n, s in enumerate(self.segments) if not s.finished()]
            return {"paused_parts": [n for n, s in left if s.paused],
                    "first_parts": [n for n, s in left if s.first]}

    def only_paused_left(self):
        with self.lock:
            left = [s for s in self.segments if not s.finished()]
            return bool(left) and all(s.paused for s in left)

    def errors(self):
        with self.lock:
            return {str(n): s.error for n, s in enumerate(self.segments)
                    if s.error and (s.end is None or s.pos < s.end)}

    def retry(self, n):
        """Try one part again now. False if this run has already ended."""
        with self.lock:
            if self.stop.is_set() or self.closing or self.error or not self.workers:
                return False
            if not 0 <= n < len(self.segments):
                raise Fatal("That part has already finished.")
            seg = self.segments[n]
            if not seg.active and not seg.finished():
                seg.error = None
                self.kicks += 1
                self._find_worker(seg)
            return True

    def set_part(self, n, paused=None, first=None):
        """Pause, resume or prioritise one part."""
        with self.lock:
            if not 0 <= n < len(self.segments):
                raise Fatal("That part has already finished.")
            seg = self.segments[n]
            if paused is not None:
                seg.paused = paused
            if first is not None:
                seg.first = first
            running = self.workers and not (self.closing or self.error or self.stop.is_set())
            if running and not seg.paused and not seg.finished() and (paused is False or first):
                self._find_worker(seg)

    def allowed(self, n):
        """How many connections make sense: small files aren't worth splitting far."""
        if not self.item["resumable"]:
            return 1
        return max(1, min(n, self.item["size"] // MIN_SPLIT)) if self.item["size"] else n

    def set_connections(self, n):
        """Change the number of connections while the download is running."""
        with self.lock:
            if not self.workers or self.closing or self.error or self.stop.is_set():
                return                   # the new number is used at the next start
            self.limit = self.allowed(n)
            for _ in range(self.limit - self._places_taken()):
                w = threading.Thread(target=self._work, daemon=True)
                self.workers.append(w)
                w.start()
            extra = sum(s.active or s.waiting for s in self.segments) - self.limit
            if extra > 0:                # newest parts go first, chosen parts last
                give = [s for s in reversed(self.segments) if s.active and s.handoff is None]
                give.sort(key=lambda s: s.first)
                for s in give[:extra]:
                    s.handoff = RELEASE

    def _places_taken(self):
        return sum(s.active or s.waiting or (s.paused and not s.finished())
                   for s in self.segments)

    def _find_worker(self, seg):
        """Get a connection onto this part now. Call with the lock held."""
        busy = [s for s in self.segments if s.active or s.waiting]
        if seg.active or seg.waiting:    # it already has one, but idle ones can help it
            if seg.first:
                for _ in range(self.limit - len(busy)):
                    w = threading.Thread(target=self._work, daemon=True)
                    self.workers.append(w)
                    w.start()
            return
        if len(busy) < self.limit:
            w = threading.Thread(target=self._work, args=(seg,), daemon=True)
            self.workers.append(w)
            w.start()
            return
        # All connections are in use, so the part with most left gives its one up.
        give = [s for s in busy if s.active and not s.paused and s.handoff is None]
        give = [s for s in give if not s.first] or give
        if give:
            max(give, key=Segment.left).handoff = seg

    def halt(self):
        """After this returns, nothing more is written to the file."""
        self.stop.set()
        with self.lock:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None

    # -- main thread of the download

    def run(self):
        try:
            self._prepare()
            if not self.stop.is_set():
                self._transfer()
        except (Fatal, Busy) as e:
            self.error = e
        except (OSError, http.client.HTTPException, ValueError) as e:
            self.error = e
        self.engine._runner_done(self)

    def _prepare(self):
        it = self.item
        with self.engine.lock:                     # a rename may be moving the file
            part = it.get("part")
            started = self.segments and part and os.path.exists(part)
        if not started:
            info = it.pop("probed", None) or probe(it["url"], it.get("headers"))
            if self.stop.is_set():
                return
            self.engine._apply_probe(self, info)
            size = it["size"]
            self.segments = [Segment(0, 0, size)]
        if it["size"]:
            done = sum(s.pos - s.start for s in self.segments)
            free = shutil.disk_usage(it["folder"]).free
            if it["size"] - done > free:
                raise Fatal("Not enough free space in the save folder.")
        # Under the engine's lock, so a rename can't move the file while it's being opened.
        with self.engine.lock:
            if self.stop.is_set():
                return
            try:
                fd = open_part(it["part"])
            except OSError as e:
                raise Fatal("Can't write to the save folder: %s" % e.strerror)
            with self.lock:
                self.fd = fd

    def _transfer(self):
        self.last_progress = time.monotonic()
        with self.lock:
            self.limit = n = self.allowed(self.item["connections"])
            self.workers = [threading.Thread(target=self._work, daemon=True) for _ in range(n)]
            for w in self.workers:
                w.start()
        saved = 0
        while True:
            with self.lock:
                if not any(w.is_alive() for w in self.workers):
                    self.closing = True
                    break
            for w in list(self.workers):
                if w.is_alive():
                    w.join(0.25)
                    break
            if self.stop.is_set():
                return
            now = time.monotonic()
            total = sum(s[1] - s[0] for s in self.snapshot())
            if not self.samples or now - self.samples[-1][0] >= 0.25:
                self.samples.append((now, total))
                with self.lock:
                    for s in self.segments:
                        if s.active:
                            s.samples.append((now, s.pos))
            if now - saved >= 1:
                saved = now
                self.engine._checkpoint(self)
        if self.error is None and not self.stop.is_set():
            if self.only_paused_left():
                return
            if not all(s.finished() for s in self.segments):
                raise ConnectionError("The connection was lost.")
            os.fsync(self.fd)

    # -- worker threads

    def _take(self, wanted=None):
        with self.lock:
            if sum(s.active or s.waiting for s in self.segments) >= self.limit:
                return None              # the number of connections was lowered
            free = [s for s in self.segments
                    if not s.active and not s.paused and not s.finished()]
            if wanted in free:
                seg = wanted
            elif free:                   # parts that haven't failed go first
                seg = min(free, key=lambda s: (not s.first, s.waiting, bool(s.error), s.start))
            else:
                busy = [s for s in self.segments if s.active and not s.paused
                        and s.end is not None and s.left() >= 2 * MIN_SPLIT]
                big = max(busy, key=lambda s: (s.first, s.left()), default=None)
                if not big or not self.item["resumable"]:
                    return None
                # A paused part keeps its connection's place, so resuming it doesn't leave
                # another part waiting. Asking for a part first overrides that.
                if not big.first and self._places_taken() >= self.limit:
                    return None
                mid = big.pos + big.left() // 2
                seg = Segment(mid, mid, big.end)
                seg.first = big.first
                big.end = mid
                self.segments.append(seg)
            seg.active = True
            seg.samples.clear()
            return seg

    def _work(self, wanted=None):
        fails = 0
        while not self.stop.is_set() and self.error is None:
            seg = self._take(wanted)
            wanted = None
            if seg is None:
                return
            before = seg.pos
            err = None
            try:
                self._fetch(seg)
            except Exception as e:       # classified below; must never kill the app
                err = e
            with self.lock:
                seg.active = False
                wanted, seg.handoff = seg.handoff, None
                if wanted is RELEASE:
                    wanted = None
                others = any(s.active or s.waiting for s in self.segments if s is not seg)
                if err is not None and not self.stop.is_set():
                    seg.error = str(err) or "The connection was lost."
                    # Set here, with active, so no other worker thinks this part is abandoned.
                    seg.waiting = isinstance(err, (Busy, OSError, http.client.HTTPException))
            if err is None or self.stop.is_set():
                fails = 0
                continue
            if isinstance(err, (Fatal, Busy)) and others and not getattr(err, "whole", 0):
                seg.waiting = False
                return                   # carry on with the connections that do work
            network = isinstance(err, (Busy, OSError, http.client.HTTPException))
            if not network or getattr(err, "disk", False):
                self.error = err
                return
            fails = 0 if seg.pos > before else fails + 1
            self.reason = str(err)
            if time.monotonic() - self.last_progress > self.engine.give_up_after:
                self.error = err
                return
            if wanted is not None:
                seg.waiting = False
                continue
            self._back_off(seg, min(10, 0.5 * 2 ** fails))
            wanted = seg

    def _back_off(self, seg, secs):
        until, kicks = time.monotonic() + secs, self.kicks
        while time.monotonic() < until and self.kicks == kicks and self.error is None \
                and not seg.paused:
            if self.stop.wait(0.1):
                break
        seg.waiting = False

    def _refuse_page(self, resp):
        """Stop if the link has started to open a web page, unless that's what was asked for."""
        if is_page(resp) and not expects_page(self.item):
            resp.close()
            raise web_page_error(self.item["url"], resp)

    def _fetch(self, seg):
        it = self.item
        if it["resumable"]:
            with self.lock:
                pos, end = seg.pos, seg.end
            resp = open_url(it["url"], it.get("headers"), "%d-%d" % (pos, end - 1),
                            it.get("validator"))
            self._refuse_page(resp)
            m = re.match(r"bytes\s+(\d+)-\d+/(\d+|\*)", resp.headers.get("Content-Range", ""))
            if resp.status != 206 or not m or int(m.group(1)) != pos or \
                    (m.group(2) != "*" and int(m.group(2)) != it["size"]):
                resp.close()
                e = Fatal("The file on the server has changed since this download "
                          "started. Restart it to get the new version.")
                e.whole = True
                raise e
        else:
            resp = open_url(it["url"], it.get("headers"))
            self._refuse_page(resp)      # before it can replace what has been saved
            with self.lock:
                seg.pos = 0              # this server can only send from the start
        with resp:
            while not self.stop.is_set() and self.error is None \
                    and not seg.paused and seg.handoff is None:
                data = resp.read1(self.engine.limiter.chunk())
                if not data:
                    with self.lock:
                        if seg.end is None:
                            seg.end = it["size"] = seg.pos
                        elif seg.pos < seg.end:
                            raise ConnectionError("The connection was lost.")
                    return
                with self.lock:
                    if self.stop.is_set() or self.fd is None:
                        return
                    if seg.end is not None:
                        data = data[:seg.end - seg.pos]
                    view = memoryview(data)
                    try:
                        while view:
                            n = write_at(self.fd, view, seg.pos)
                            seg.pos += n
                            view = view[n:]
                    except OSError as e:
                        f = Fatal("The disk is full." if e.errno == errno.ENOSPC
                                  else "Couldn't save the file: %s" % e.strerror)
                        f.whole = f.disk = True
                        raise f
                    self.last_progress = time.monotonic()
                    self.reason = ""
                    seg.error = None
                    finished = seg.end is not None and seg.pos >= seg.end
                if finished:
                    return
                self.engine.limiter.wait(len(data), self.stop)


def expects_page(it):
    """Whether a download is a web page itself. Ones from older versions didn't save their type."""
    return it.get("mime") == "text/html" or it["name"].lower().endswith((".html", ".htm"))


def move_to_bin(path):
    if WINDOWS:
        if not windows.has_bin(path):
            raise Fatal("The drive this file is on has no Recycle Bin. To delete the file for "
                        "good, use File Explorer.")
        if not windows.recycle(path):
            raise Fatal("Windows didn't move that file to the Recycle Bin.")
        return
    if LINUX:
        if not linux.trash(path):
            raise Fatal("That file couldn't be moved to the Trash. Some drives have none. To "
                        "delete the file, use your file manager.")
        return
    if sys.platform != "darwin":
        raise Fatal("Moving files to the Bin doesn't work on this system.")
    try:
        from Foundation import NSURL, NSFileManager
        ok = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
            NSURL.fileURLWithPath_(path), None, None)[0]
    except ImportError:
        script = ('on run argv\ntell application "Finder" to delete '
                  '(POSIX file (item 1 of argv) as alias)\nend run')
        ok = subprocess.run(["/usr/bin/osascript", "-e", script, path],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not ok:
        raise Fatal("macOS wouldn't move that file to the Bin.")


# ---------------------------------------------------------------- the engine

class Engine:
    def __init__(self, data_dir, on_complete=None, start=True):
        os.makedirs(data_dir, mode=0o700, exist_ok=True)
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.closed = False
        self.on_complete = on_complete
        self.give_up_after = GIVE_UP_AFTER
        self.limiter = Limiter()
        self.runners = {}
        self.items = {}
        self.awake = None
        path = os.path.join(data_dir, "haul.db")
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS items"
                        "(id TEXT PRIMARY KEY, status TEXT, finished_at REAL, data TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        self.settings = dict(DEFAULTS)
        for k, v in self.db.execute("SELECT key, value FROM settings"):
            if k in DEFAULTS:
                self.settings[k] = json.loads(v)
        self.limiter.rate = self.settings["speed_limit_kb"] * 1024
        for (data,) in self.db.execute("SELECT data FROM items"):
            it = json.loads(data)
            if it["status"] == "downloading":      # was running when the app closed
                it["status"] = "queued"
            self._settle_part(it)
            self.items[it["id"]] = it
        if start:
            self.start()

    def start(self):
        threading.Thread(target=self._schedule, daemon=True).start()

    # -- persistence

    def _save(self, it):
        if self.closed:
            return
        self.db.execute("INSERT OR REPLACE INTO items VALUES(?,?,?,?)",
                        (it["id"], it["status"], it.get("finished_at"),
                         json.dumps({k: v for k, v in it.items() if k != "probed"})))

    def _checkpoint(self, r):
        with self.lock:
            if self.runners.get(r.item["id"]) is r:
                self._sync(r)
                self._save(r.item)

    def _sync(self, r):
        """Copy a runner's progress into its item."""
        self._tick(r)
        r.item["segments"] = r.snapshot()
        r.item.update(r.flags())

    def _tick(self, r):
        now = time.monotonic()
        r.item["seconds"] += now - getattr(r, "ticked", now)
        r.ticked = now

    # -- queue

    def _schedule(self):
        while not self.closed:
            try:
                self._fill_slots()
            except Exception as e:                 # keep the queue alive
                print("scheduler:", e, file=sys.stderr)
            self.wake.wait(0.5)
            self.wake.clear()

    @staticmethod
    def _order(it):
        return (it["priority"], it["added_at"])

    def _fill_slots(self):
        with self.lock:
            if self.closed:
                return
            limit = self.settings["max_parallel"]
            running = sorted((r.item for r in self.runners.values()), key=self._order)
            # If the limit was lowered, put the least urgent back in the queue.
            # Downloads that can't resume are left alone: they'd lose their progress.
            for it in reversed(running):
                if len(self.runners) <= limit:
                    break
                if it["resumable"]:
                    self._stop(it, "queued")
            now = time.time()
            ready = sorted((i for i in self.items.values() if i["status"] == "queued"
                            and max(i.get("start_at") or 0, i.get("retry_at") or 0) <= now),
                           key=self._order)
            for it in ready[:max(0, limit - len(self.runners))]:
                it.update(status="downloading", error=None, retry_at=None, start_at=None,
                          part_errors={})
                r = Runner(self, it)
                r.ticked = time.monotonic()
                self.runners[it["id"]] = r
                self._save(it)
                r.start()
            self._keep_awake(bool(self.runners) and self.settings["keep_awake"])

    def _keep_awake(self, on):
        """Stop the computer going to sleep while something is downloading."""
        if WINDOWS:                    # only the queue's thread turns this on, and close() ends it
            if on != bool(self.awake):
                windows.keep_awake(on)
                self.awake = on or None
            return
        if sys.platform != "darwin" and not LINUX:
            return
        if on and self.awake is None:
            self.awake = linux.keep_awake() if LINUX else subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        elif not on and self.awake is not None:
            self.awake.terminate()
            self.awake.wait()
            self.awake = None

    def _stop(self, it, status):
        r = self.runners.pop(it["id"], None)
        if r:
            r.halt()
            self._sync(r)
        it["status"] = status
        self._save(it)

    # -- called from runner threads

    def _apply_probe(self, r, info):
        with self.lock:
            it = r.item
            if self.runners.get(it["id"]) is not r:
                return
            if not it.get("named"):
                it["name"] = info["name"]
            it.update(size=info["size"], resumable=info["resumable"],
                      validator=info["validator"], mime=info["mime"])
            try:
                os.makedirs(it["folder"], exist_ok=True)
            except OSError as e:
                raise Fatal("Can't use the save folder: %s" % e.strerror)
            it["name"] = self._free_name(it)
            it["part"] = os.path.join(it["folder"], it["name"] + PART_SUFFIX)
            self._save(it)

    def _names_in_use(self, it):
        """Lower-case names that other unfinished downloads in the same folder hold.

        A part file's name is held too, as versions before this one didn't rename it.
        Otherwise a new download could be given the same part file and ruin both.
        """
        others = [i for i in self.items.values()
                  if i is not it and i["status"] in UNFINISHED
                  and os.path.normcase(i["folder"]) == os.path.normcase(it["folder"])]
        parts = {os.path.basename(i["part"])[:-len(PART_SUFFIX)].lower()
                 for i in others if i.get("part")}
        return parts | {i["name"].lower() for i in others}

    def _free_name(self, it):
        taken = self._names_in_use(it)
        stem, ext = split_ext(it["name"])
        name, n = it["name"], 1
        while name.lower() in taken or os.path.exists(os.path.join(it["folder"], name)):
            n += 1
            name = "%s (%d)%s" % (stem, n, ext)
        return name

    def _runner_done(self, r):
        done = None
        with self.lock:
            it = r.item
            if self.closed or self.runners.get(it["id"]) is not r:
                return
            r.halt()
            del self.runners[it["id"]]
            self._sync(r)
            it["part_errors"] = r.errors()
            err = r.error
            unfinished = any(e is None or p < e for _, p, e in it["segments"])
            if err is None and unfinished:
                # Only paused parts were left. If one was resumed just now, go round again.
                it["status"] = "paused" if r.only_paused_left() else "queued"
            elif err is None:
                try:
                    it["name"] = self._free_name(it)
                    final = os.path.join(it["folder"], it["name"])
                    move(it["part"], final)
                    self._finish(it, final)
                    done = it
                except OSError as e:
                    it.update(status="error", error="Couldn't save the file: %s" % e.strerror)
            elif isinstance(err, Fatal) or it["retries"] >= MAX_AUTO_RETRIES:
                text = str(err) or "The download failed."
                if getattr(err, "link", False):
                    text += " To carry on, get a new link and press Replace link."
                it.update(status="error", error=text)
            else:
                moved = sum(s[1] - s[0] for s in it["segments"])
                if moved > it.get("retry_mark", 0):
                    it["retries"] = 0
                it["retry_mark"] = moved
                it["retries"] += 1
                it.update(status="queued", error="The connection was lost.",
                          retry_at=time.time() + min(900, 10 * 2 ** it["retries"]))
            self._save(it)
        if done:
            self._mark_downloaded(done)
            if self.on_complete:
                self.on_complete(done)
        self.wake.set()

    @staticmethod
    def _finish(it, path):
        it.update(status="completed", path=path, finished_at=time.time(),
                  headers={}, segments=[], part=None, error=None, retry_at=None, start_at=None)

    @staticmethod
    def _mark_downloaded(it):
        """Tag the file as web content so the system checks apps before opening them."""
        if WINDOWS:
            windows.mark_from_web(it["path"])
        if sys.platform == "darwin":
            tag = "0081;%x;Download Manager;" % int(time.time())
            subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine", tag, it["path"]],
                           stderr=subprocess.DEVNULL)

    # -- actions

    def add(self, url, folder=None, name=None, priority=1, start_at=None,
            connections=None, headers=None, probed=None):
        url = clean_url(url)
        folder = os.path.abspath(os.path.expanduser(folder or self.settings["folder"]))
        lo, hi = LIMITS["connections"]
        with self.lock:
            it = {
                "id": uuid.uuid4().hex[:12], "url": url, "folder": folder,
                "name": safe_name(name) if name else filename_from({}, url),
                "named": bool(name), "size": None, "resumable": False, "validator": None,
                "status": "queued", "priority": min(2, max(0, int(priority))),
                "start_at": float(start_at) if start_at else None, "retry_at": None,
                "retries": 0, "added_at": time.time(), "finished_at": None,
                "connections": min(hi, max(lo, int(connections or self.settings["connections"]))),
                "segments": [], "part": None, "path": None, "error": None, "seconds": 0,
                "headers": headers or {},
            }
            if probed:
                it.update(probed=probed, size=probed["size"], resumable=probed["resumable"])
                if not name:
                    it["name"] = probed["name"]
            self.items[it["id"]] = it
            self._save(it)
        self.wake.set()
        return it["id"]

    def get(self, item_id):
        it = self.items.get(item_id)
        if not it:
            raise Fatal("That download is no longer in the list.")
        return it

    def pause(self, item_id, status="paused"):
        with self.lock:
            it = self.get(item_id)
            if it["status"] in UNFINISHED:
                it["retry_at"] = None
                it["error"] = None
                self._stop(it, status)
        self.wake.set()

    def stop(self, item_id):
        """Like pause, but 'Resume all' leaves it alone. Progress is kept."""
        self.pause(item_id, "stopped")

    def resume(self, item_id):
        """Also 'start now' for scheduled or waiting downloads. Resumes every part."""
        with self.lock:
            it = self.get(item_id)
            if it["status"] in UNFINISHED and item_id not in self.runners:
                it["paused_parts"] = []
            self._requeue(it)

    def _requeue(self, it):
        with self.lock:
            if it["status"] in ("paused", "stopped", "error", "queued"):
                it.update(status="queued", error=None, retry_at=None, start_at=None, retries=0)
                self._save(it)
        self.wake.set()

    def retry_part(self, item_id, n):
        with self.lock:
            it = self.get(item_id)
            r = self.runners.get(item_id)
            if r:
                r.retry(int(n))
            elif it["status"] in ("error", "queued"):
                self._requeue(it)        # everything has stopped, so start it all again

    def set_part(self, item_id, n, paused=None, first=None):
        with self.lock:
            it = self.get(item_id)
            n = int(n)
            if it["status"] not in UNFINISHED:
                return
            if paused and not it["resumable"]:
                raise Fatal("This server can't resume, so its parts can't be paused.")
            r = self.runners.get(item_id)
            if r and r.segments:
                r.set_part(n, paused, first)
                it.update(r.flags())
            else:
                if not 0 <= n < len(it.get("segments") or []):
                    raise Fatal("That part has already finished.")
                for key, on in (("paused_parts", paused), ("first_parts", first)):
                    if on is not None:
                        rest = [x for x in it.get(key) or [] if x != n]
                        it[key] = rest + [n] if on else rest
                if paused is False:
                    self._requeue(it)
            self._save(it)

    def restart(self, item_id):
        with self.lock:
            it = self.get(item_id)
            if it["status"] in UNFINISHED:
                self._stop(it, "queued")
                self._forget_progress(it)
                it.update(error=None, retry_at=None, start_at=None, retries=0)
                self._save(it)
        self.wake.set()

    def _forget_progress(self, it):
        self._drop_part(it)
        it.update(segments=[], size=None, retry_mark=0, seconds=0, part_errors={},
                  paused_parts=[], first_parts=[])

    def replace_url(self, item_id, url, from_zero=False):
        """Carry on from another link to the same file, for when the old one has expired.

        The new link is checked first, without the lock as it can take a while. Nothing
        changes unless it leads to the same file. Progress is given up only with from_zero.
        """
        url = clean_url(url)
        with self.lock:
            it = self.get(item_id)
            if it["status"] not in UNFINISHED:
                raise Fatal("This download has already finished.")
            before = (it["url"], it["size"], it["validator"])
            saved = self._saved_sample(it)
            resumable = it["resumable"]
            # Nothing is known about the file if the first link had already expired.
            page_is_wrong = bool(saved or it.get("mime")) and not expects_page(it)
            headers = dict(it.get("headers") or {})
        old, new = urllib.parse.urlsplit(before[0]), urllib.parse.urlsplit(url)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            headers.pop("Cookie", None)            # they belong to the old site
            headers.pop("Referer", None)
        try:
            info = probe(url, headers, timeout=10)
            _, size, validator = before
            # The old link may not have been able to resume when this one can.
            keep = bool(saved) and info["resumable"] and size is not None and (
                info["size"], info["validator"]) == (size, validator) and self._matches(
                    url, headers, *saved)
            same = keep or not (saved and resumable) and (
                size is None or info["size"] in (None, size))
        except (OSError, http.client.HTTPException):
            raise Fatal("Couldn't reach that link. Check it and your connection, then try again.")
        if not same or info["mime"] == "text/html" and page_is_wrong:
            if info["mime"] == "text/html":
                raise Fatal("That link opens a web page, not the file. Copy the link of the "
                            "download itself.")
            if resumable and not info["resumable"] and info["size"] == size:
                raise Fatal("That link can't resume a download partway. Your progress is kept.")
            raise Fatal("That link leads to a different file or version, so this download can't "
                        "carry on from it. Add it as a new download instead.")
        if saved and not keep and not from_zero:
            err = Fatal("This server can't resume, so the new link would start again from zero. "
                        "Your progress is kept unless you choose that.")
            err.from_zero = True
            raise err
        with self.lock:
            it = self.get(item_id)
            if it["status"] not in UNFINISHED or (not saved and self._saved_sample(it)) or \
                    (it["url"], it["size"], it["validator"]) != before:
                raise Fatal("The download changed while the link was being checked. Try again.")
            if item_id in self.runners or it["status"] == "error":
                self._stop(it, "queued")
            if keep:
                it["resumable"] = True
            else:
                self._forget_progress(it)
            it.pop("probed", None)
            it.update(url=url, headers=headers, error=None, retry_at=None, retries=0,
                      part_errors={})
            self._save(it)
        self.wake.set()

    def _saved_sample(self, it):
        """(position, bytes) from the longest stretch saved so far, or None if there is none.

        Call with the lock held, so a rename can't move the file.
        """
        r = self.runners.get(it["id"])
        segments = (r.snapshot() if r else None) or it.get("segments") or []
        start, pos, _ = max(segments, key=lambda s: s[1] - s[0], default=(0, 0, 0))
        if pos == start or not it.get("part"):
            return None
        start = max(start, pos - SAMPLE)
        try:
            with open(it["part"], "rb") as f:
                f.seek(start)
                return start, f.read(pos - start)
        except FileNotFoundError:
            return None                            # deleted by someone, so it starts again

    @staticmethod
    def _matches(url, headers, start, data):
        """Whether a link has these bytes at this position."""
        if not data:
            return False
        try:
            resp = open_url(url, headers, "%d-%d" % (start, start + len(data) - 1), timeout=10)
        except Fatal as e:
            if str(e) == "RANGE":
                return False
            raise
        with resp:
            return resp.status == 206 and resp.read(len(data)) == data

    def delete(self, item_id, bin_file=False):
        """Take a download off the list. A finished file stays unless bin_file is set."""
        if WINDOWS and bin_file:       # without the lock, as Windows may ask a question first
            it = self.get(item_id)
            if it["status"] == "completed" and os.path.exists(it["path"]):
                move_to_bin(it["path"])
        with self.lock:
            it = self.get(item_id)
            if it["status"] in UNFINISHED:
                self._stop(it, "stopped")
                self._drop_part(it)
            elif bin_file and it["path"] and os.path.exists(it["path"]):
                move_to_bin(it["path"])
            del self.items[item_id]
            self.db.execute("DELETE FROM items WHERE id=?", (item_id,))
        self.wake.set()

    @staticmethod
    def _drop_part(it):
        if it.get("part"):
            try:
                remove(it["part"])
            except FileNotFoundError:
                pass
            it["part"] = None

    def set_connections(self, item_id, value):
        lo, hi = LIMITS["connections"]
        with self.lock:
            it = self.get(item_id)
            if it["part"] and not it["resumable"]:
                raise Fatal("This server allows only one connection for each file.")
            it["connections"] = min(hi, max(lo, int(value)))
            r = self.runners.get(item_id)
            if r:
                r.set_connections(it["connections"])
            self._save(it)

    def rename(self, item_id, name):
        """Rename a download and its file, running or not."""
        if not str(name or "").strip():
            raise Fatal("Type a name first.")
        with self.lock:
            it = self.get(item_id)
            new = safe_name(str(name))
            if not split_ext(new)[1]:
                new = safe_name(new + split_ext(it["name"])[1])
            if new == it["name"]:
                return
            finished = it["status"] == "completed"
            if finished and not (it["path"] and os.path.exists(it["path"])):
                raise Fatal("The file has been moved or deleted.")
            target = os.path.join(it["folder"], new)
            # Changing only capitals finds the file itself, which is fine.
            clash = os.path.lexists(target) and not (
                finished and os.path.exists(target) and os.path.samefile(target, it["path"]))
            if clash or new.lower() in self._names_in_use(it):
                raise Fatal("That folder already has a file called %s. Choose another name." % new)
            if finished:
                try:
                    move(it["path"], target)
                except OSError as e:
                    raise Fatal("Couldn't rename the file: %s" % e.strerror)
                it["path"] = target
            elif it.get("part"):
                self._move_part(it, new)
            it.update(name=new, named=True)
            self._save(it)

    def _move_part(self, it, name):
        """Rename an unfinished download's file. A running download keeps writing to it.

        Both names are saved first, so quitting partway doesn't lose the file.
        """
        old, new = it["part"], os.path.join(it["folder"], name + PART_SUFFIX)
        if new == old:
            return
        if os.path.lexists(new) and not (
                os.path.exists(new) and os.path.exists(old) and os.path.samefile(new, old)):
            raise Fatal("That folder already has a file called %s. Choose another name."
                        % os.path.basename(new))
        before = dict(it)
        it.update(name=name, named=True, part=new, part_was=old)
        self._save(it)
        try:
            move(old, new)
        except FileNotFoundError:
            pass                                   # not created yet, or deleted by someone
        except OSError as e:
            it.pop("part_was")
            it.update(name=before["name"], named=before.get("named"), part=old)
            self._save(it)
            raise Fatal("Couldn't rename the file: %s" % e.strerror)
        it.pop("part_was")

    @staticmethod
    def _settle_part(it):
        """Finish a rename that was cut short when the app quit."""
        old = it.pop("part_was", None)
        if old and os.path.lexists(old):
            try:
                if os.path.lexists(it["part"]):
                    raise FileExistsError
                move(old, it["part"])
            except OSError:
                it["part"] = old                   # it still works under its old name

    def set_priority(self, item_id, value):
        with self.lock:
            it = self.get(item_id)
            it["priority"] = min(2, max(0, int(value)))
            self._save(it)
        self.wake.set()

    def pause_all(self):
        for i in [i["id"] for i in list(self.items.values())
                  if i["status"] in ("queued", "downloading") and not i.get("start_at")]:
            self.pause(i)

    def resume_all(self):
        for i in [i["id"] for i in list(self.items.values()) if i["status"] == "paused"]:
            self.resume(i)

    def again(self, item_id):
        it = self.get(item_id)
        return self.add(it["url"], folder=it["folder"], connections=it["connections"])

    def clear_history(self):
        """Forget finished downloads. The files are not touched."""
        with self.lock:
            for i in [i["id"] for i in self.items.values() if i["status"] == "completed"]:
                self.delete(i)

    def update_settings(self, changes):
        with self.lock:
            new = {}
            for k, v in changes.items():
                if k in LIMITS:
                    lo, hi = LIMITS[k]
                    new[k] = min(hi, max(lo, int(v)))
                elif k == "theme":
                    if v not in THEMES:
                        raise Fatal("Choose system, light or dark.")
                    new[k] = v
                elif k == "keep_awake":
                    if not isinstance(v, bool):
                        raise Fatal("Choose on or off.")
                    new[k] = v
                elif k == "folder":
                    path = os.path.abspath(os.path.expanduser(str(v)))
                    if not os.path.isdir(path):
                        raise Fatal("That folder doesn't exist: %s" % path)
                    new[k] = path
            for k, v in new.items():
                self.settings[k] = v
                self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v)))
            self.limiter.rate = self.settings["speed_limit_kb"] * 1024
        self.wake.set()

    # -- views

    def state(self):
        now = time.time()
        with self.lock:
            out, total = [], 0
            for it in sorted((i for i in self.items.values() if i["status"] in UNFINISHED),
                             key=lambda i: i["added_at"]):
                r = self.runners.get(it["id"])
                if r and r.segments:
                    parts = r.parts()
                else:
                    failed = it.get("part_errors") or {}
                    parts = [describe_part(n, *s, 0, failed.get(str(n)),
                                           "failed" if str(n) in failed else "waiting",
                                           n in (it.get("paused_parts") or []),
                                           n in (it.get("first_parts") or []))
                             for n, s in enumerate(it.get("segments") or [])]
                speed = r.speed() if r else 0
                total += speed
                done = sum(p["pos"] - p["start"] for p in parts)
                status = it["status"]
                if status == "queued" and (it.get("start_at") or 0) > now:
                    status = "scheduled"
                elif status == "queued" and (it.get("retry_at") or 0) > now:
                    status = "retrying"
                out.append({
                    "id": it["id"], "name": it["name"], "url": it["url"], "status": status,
                    "size": it["size"], "done": done, "resumable": it["resumable"],
                    "parts": parts, "speed": speed,
                    "seconds": it["seconds"] + (time.monotonic() - r.ticked if r else 0), "connections": r.live() if r else 0,
                    "max_connections": it["connections"],
                    "limit": r.limit if r and r.workers else it["connections"],
                    "error": it["error"] or (r.reason if r else None), "priority": it["priority"],
                    "start_at": it["start_at"], "retry_at": it["retry_at"],
                    "folder": it["folder"], "known": it["part"] is not None,
                })
            hist = [i for i in self.items.values() if i["status"] == "completed"]
            last = max((i["finished_at"] for i in hist), default=0)
            return {"items": out, "speed": total, "running": len(self.runners),
                    "settings": self.settings, "history_count": len(hist), "last_finished": last}

    def history(self, query=""):
        q = query.lower().strip()
        with self.lock:
            rows = sorted((i for i in self.items.values() if i["status"] == "completed"
                           and (q in i["name"].lower() or q in i["url"].lower())),
                          key=lambda i: -i["finished_at"])
            return [{"id": i["id"], "name": i["name"], "url": i["url"],
                     "size": i["size"], "finished_at": i["finished_at"],
                     "seconds": i["seconds"], "folder": i["folder"],
                     "exists": bool(i["path"] and os.path.exists(i["path"]))} for i in rows]

    def finished_since(self, when):
        """How many downloads in the history finished after this time."""
        with self.lock:
            return sum(i["status"] == "completed" and i["finished_at"] > when
                       for i in self.items.values())

    def close(self):
        with self.lock:
            if self.closed:
                return
            for r in list(self.runners.values()):
                r.halt()
                self._sync(r)
                self._save(r.item)
            self.runners.clear()
            self._keep_awake(False)
            self.closed = True
            self.db.close()
        self.wake.set()
