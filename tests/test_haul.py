"""Run with: python3 -m unittest discover tests -v"""
import ctypes
import hashlib
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import haul                                                     # noqa: E402
import haul.__main__ as app                                     # noqa: E402
from haul import menubar                                         # noqa: E402
from haul import engine as eng                                   # noqa: E402
from haul import server                                          # noqa: E402
from haul.server import make_server                              # noqa: E402

DATA = random.Random(1).randbytes(12 * 1024 * 1024)


class Site(ThreadingHTTPServer):
    """A file server that can be slow, flaky, limited or old-fashioned."""
    daemon_threads = True
    request_queue_size = 64             # with fewer, some parts wait a second to connect

    def __init__(self):
        super().__init__(("127.0.0.1", 0), SiteHandler)
        self.reset()
        self.base = "http://127.0.0.1:%d" % self.server_port
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def reset(self):
        self.etag, self.down, self.data = '"v1"', False, DATA
        self.live, self.peak = {}, {}   # connections per path, now and at most
        self.ranges, self.cookies = [], []
        self.fast = False               # makes "slow" links quick, once a test has seen enough
        self.broken = True              # whether "badpart" links refuse the last quarter
        self.token = "new"              # links with any other "token=" have expired
        self.expired_page = None        # what they open instead of an error: "signin" or "page"
        self.lock = threading.Lock()

    def expired(self, path):
        return "token=" in path and not path.endswith("token=" + self.token)

    def handle_error(self, *a):
        pass


class SiteHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        s, path = self.server, self.path
        live = s.live
        s.cookies.append((path, self.headers.get("Cookie")))
        if s.down:
            self.connection.close()
            return
        if path.startswith("/away"):
            self.send_response(302)
            self.send_header("Location", s.base.replace("127.0.0.1", "localhost") + "/file.bin")
            self.end_headers()
            return
        if path.startswith("/missing"):
            return self.send_error(404)
        if s.expired(path) and s.expired_page == "signin":      # as Google Drive does
            self.send_response(302)
            self.send_header("Location", "/signin/identifier")
            self.end_headers()
            return
        if path.startswith("/signin") or s.expired(path) and s.expired_page:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<title>Sign in</title>" * 50)
            self.close_connection = True
            return
        if s.expired(path):
            return self.send_error(403)
        data = b"" if "empty" in path else s.data
        rng = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        if self.headers.get("If-Range") not in (None, s.etag):
            rng = None
        if "norange" in path or "chunked" in path:
            rng = None
        lo, hi = 0, len(data)
        if rng:
            lo = int(rng[1])
            hi = min(len(data), int(rng[2]) + 1 if rng[2] else len(data))
            if lo >= len(data):
                return self.send_error(416)
        real = hi - lo > 1
        if "badpart" in path and s.broken and real and lo >= len(data) * 3 // 4:
            return self.send_error(403)
        with s.lock:
            if "limited" in path and real and live.get(path, 0) >= 2:
                busy = True
            else:
                busy = False
                live[path] = live.get(path, 0) + real
                s.peak[path] = max(s.peak.get(path, 0), live[path])
                if real:
                    s.ranges.append(lo)
        if busy:
            return self.send_error(503)
        try:
            self.send_response(206 if rng else 200)
            if rng:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (lo, hi - 1, len(data)))
            self.send_header("ETag", s.etag)
            if "named" in path:
                self.send_header("Content-Disposition",
                                 "attachment; filename=\"x.zip\"; filename*=UTF-8''..%2Fr%C3%A9sum%C3%A9.zip")
            if "page" in path:
                self.send_header("Content-Type", "text/html")
            if "chunked" not in path:
                self.send_header("Content-Length", str(hi - lo))
            self.end_headers()
            left = 700_000 if "flaky" in path else None
            while lo < hi and not s.down and not s.expired(path):
                piece = data[lo:min(hi, lo + 32768)]
                self.wfile.write(piece)
                lo += len(piece)
                if "slow" in path and not s.fast:
                    time.sleep(0.02)
                if left is not None:
                    left -= len(piece)
                    if left <= 0:
                        break
        except OSError:
            pass
        finally:
            with s.lock:
                live[path] -= real
            self.close_connection = True


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Site()

    def setUp(self):
        self.site.reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "out")
        os.mkdir(self.out)
        self.e = self.boot()

    def boot(self):
        e = eng.Engine(os.path.join(self.tmp.name, "data"))
        e.update_settings({"folder": self.out})
        return e

    def tearDown(self):
        self.e.close()
        self.tmp.cleanup()

    def add(self, path, **kw):
        return self.e.add(self.site.base + path, **kw)

    def until(self, test, secs=30):
        end = time.time() + secs
        while time.time() < end:
            if test():
                return
            time.sleep(0.02)
        self.fail("timed out: %s" % json.dumps(self.e.state()["items"])[:800])

    def status(self, i):
        return self.e.items[i]["status"]

    def done_bytes(self, i):
        return next((x["done"] for x in self.e.state()["items"] if x["id"] == i), 0)

    def finish(self, i, data=DATA):
        self.site.fast = True
        self.until(lambda: self.status(i) in ("completed", "error"))
        self.assertEqual(self.status(i), "completed", self.e.items[i]["error"])
        with open(self.e.items[i]["path"], "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).digest(), hashlib.sha256(data).digest())
        self.assertFalse([n for n in os.listdir(self.out) if n.endswith(eng.PART_SUFFIX)
                          and self.e.items[i]["name"] in n])


class Downloads(Base):
    def test_pause_and_resume_keeps_progress(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 3_000_000)
        self.e.pause(i)
        kept, name = self.done_bytes(i), self.e.items[i]["part"]
        places = {p for _, p, e in self.e.items[i]["segments"] if p < e}
        with open(name, "rb") as f:
            before = f.read()
        time.sleep(0.5)
        with open(name, "rb") as f:
            self.assertEqual(before, f.read(), "file changed while paused")
        self.assertEqual(self.done_bytes(i), kept)
        self.site.ranges.clear()
        self.e.resume(i)
        self.finish(i)
        self.assertLessEqual(places, set(self.site.ranges), "every part carried on from its place")

    def test_rapid_pause_resume(self):
        i = self.add("/slow.bin")
        for _ in range(15):
            time.sleep(0.06)
            self.e.pause(i)
            self.e.resume(i)
        self.finish(i)

    def test_stop_keeps_progress_and_resume_all_skips_it(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 2_000_000)
        self.e.stop(i)
        kept = self.done_bytes(i)
        self.e.resume_all()
        time.sleep(0.7)
        self.assertEqual((self.status(i), self.done_bytes(i)), ("stopped", kept))
        self.e.resume(i)
        self.finish(i)

    def test_elapsed_time_leaves_out_pauses(self):
        self.e.update_settings({"speed_limit_kb": 1000})
        i = self.add("/file.bin")
        time.sleep(0.8)
        self.e.pause(i)
        used = self.e.state()["items"][0]["seconds"]
        self.assertTrue(0.4 < used < 1.3, used)
        time.sleep(0.4)
        self.assertEqual(self.e.state()["items"][0]["seconds"], used)
        self.e.update_settings({"speed_limit_kb": 0})
        self.e.resume(i)
        self.finish(i)
        self.assertGreaterEqual(self.e.history()[0]["seconds"], used)

    def test_survives_quit(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 3_000_000)
        self.e.close()
        places = {pos for _, pos, end in self.e.items[i]["segments"] if pos < end}
        self.site.ranges.clear()
        self.e = self.boot()
        self.assertGreater(self.done_bytes(i), 2_900_000)
        self.finish(i)
        # A part that had no data yet starts at its beginning, which can be byte 0.
        self.assertLessEqual(places, set(self.site.ranges), "every part carried on from its place")

    def test_dropped_connections(self):
        self.finish(self.add("/flaky.bin"))

    def test_outage_frees_slot_then_recovers(self):
        self.e.give_up_after = 0.5
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 2_000_000)
        self.site.down = True
        self.until(lambda: self.e.items[i]["retry_at"])
        self.assertEqual(self.e.state()["items"][0]["status"], "retrying")
        self.site.down = False
        self.e.resume(i)
        self.finish(i)

    def test_no_range_support_and_unknown_size(self):
        self.finish(self.add("/norange.bin"))
        self.finish(self.add("/chunked.bin"))
        self.finish(self.add("/empty.bin"), b"")

    def test_changed_file_is_not_mixed(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 2_000_000)
        self.e.pause(i)
        self.site.etag, self.site.data = '"v2"', DATA[::-1]
        self.e.resume(i)
        self.until(lambda: self.status(i) == "error")
        self.assertIn("changed", self.e.items[i]["error"])
        self.e.restart(i)
        self.finish(i, DATA[::-1])

    def parts(self):
        return self.e.state()["items"][0]["parts"]

    def test_parts_report_progress_and_speed(self):
        i = self.add("/slow.bin")
        self.until(lambda: sum(p["speed"] > 0 for p in self.parts()) >= 4)
        item = self.e.state()["items"][0]
        self.assertEqual(sum(p["pos"] - p["start"] for p in item["parts"]), item["done"])
        spans = sorted((p["start"], p["end"]) for p in item["parts"])
        self.assertEqual([a for a, _ in spans[1:]] + [len(DATA)], [b for _, b in spans])
        self.finish(i)

    def start_parts(self, n=4, path="/slow.bin"):
        i = self.add(path, connections=n)
        self.until(lambda: sum(p["state"] == "active" and p["pos"] > p["start"]
                               for p in self.parts()) == n)
        return i

    def test_pause_one_part_then_resume_it(self):
        i = self.start_parts()
        self.e.set_part(i, 0, paused=True)
        time.sleep(0.2)
        held = self.parts()[0]
        self.until(lambda: self.status(i) == "paused")
        left = [p for p in self.parts() if p["state"] != "done"]
        self.assertEqual([(p["n"], p["state"], p["pos"]) for p in left], [(0, "paused", held["pos"])])
        self.assertEqual(self.e.state()["running"], 0, "the slot is free for other downloads")
        self.e.close()
        self.e = self.boot()
        time.sleep(0.7)
        self.assertEqual((self.status(i), self.parts()[0]["state"]), ("paused", "paused"))
        self.site.ranges.clear()
        self.e.set_part(i, 0, paused=False)
        self.finish(i)
        self.assertEqual(min(self.site.ranges), held["pos"], "it carried on, not restarted")

    def test_pausing_a_part_does_not_create_another(self):
        self.site.data = DATA * 3
        i = self.start_parts()
        for n in (1, 3, 1):
            self.e.set_part(i, n, paused=True)
            time.sleep(0.3)
            self.assertEqual([p["state"] for p in self.parts()].count("active"), 3)
            self.e.set_part(i, n, paused=False)
            self.until(lambda: [p["state"] for p in self.parts()] == ["active"] * 4, 2)
        self.finish(i, DATA * 3)

    def test_first_uses_idle_connections_straight_away(self):
        self.site.data = DATA * 3
        i = self.start_parts()
        self.e.set_part(i, 0, paused=True)
        time.sleep(0.6)
        self.e.set_part(i, 3, first=True)
        self.until(lambda: len(self.parts()) == 5, 2)
        self.assertTrue(self.parts()[4]["first"])
        self.e.set_part(i, 0, paused=False)
        self.finish(i, DATA * 3)

    def live(self):
        return self.e.state()["items"][0]["connections"]

    def test_change_connections_while_running(self):
        self.site.data = DATA * 4
        i = self.start_parts(4)
        before = self.done_bytes(i)
        self.e.set_connections(i, 10)
        self.until(lambda: self.live() == 10, 3)
        self.assertGreaterEqual(self.done_bytes(i), before)
        self.e.set_connections(i, 2)
        self.until(lambda: self.live() == 2, 3)
        time.sleep(0.5)
        self.assertEqual(self.live(), 2)
        self.e.set_connections(i, 99)
        self.assertEqual(self.e.items[i]["connections"], 16)
        self.finish(i, DATA * 4)

    def test_more_connections_than_the_server_allows(self):
        self.site.data = DATA * 2
        i = self.add("/limited-slow.bin", connections=2)
        self.until(lambda: self.live() == 2)
        self.e.set_connections(i, 8)
        before = self.done_bytes(i)
        self.until(lambda: self.done_bytes(i) > before + 2_000_000)
        self.finish(i, DATA * 2)

    def test_change_connections_while_paused(self):
        self.site.data = DATA * 3
        i = self.start_parts(3)
        self.e.pause(i)
        self.e.set_connections(i, 6)
        self.e.resume(i)
        self.until(lambda: self.live() == 6, 4)
        for n in (1, 9, 2, 12, 3, 7) * 3:
            self.e.set_connections(i, n)
            time.sleep(0.03)
        self.finish(i, DATA * 3)

    def test_resuming_the_download_resumes_every_part(self):
        i = self.start_parts()
        for n in range(4):
            self.e.set_part(i, n, paused=True)
        self.until(lambda: self.status(i) == "paused")
        self.e.resume(i)
        self.finish(i)

    def test_resumed_part_starts_even_when_connections_are_busy(self):
        self.site.data = DATA * 3
        i = self.start_parts()
        self.e.set_part(i, 2, first=True)
        self.e.set_part(i, 1, paused=True)
        self.until(lambda: len(self.parts()) > 4, 5)      # its connection moved on
        held = self.parts()[1]
        self.e.set_part(i, 1, paused=False)
        self.until(lambda: self.parts()[1]["pos"] > held["pos"], 2)
        self.assertLessEqual(self.e.state()["items"][0]["connections"], 4)
        self.finish(i, DATA * 3)

    def test_free_connections_help_the_first_part(self):
        self.site.data = DATA * 3
        i = self.start_parts()
        chosen = self.parts()[3]
        self.e.set_part(i, 3, first=True)
        self.e.set_part(i, 0, paused=True)
        self.until(lambda: len(self.parts()) > 4, 5)
        new = self.parts()[4]
        self.assertTrue(chosen["start"] < new["start"] < chosen["end"] and new["first"])
        self.e.set_part(i, 0, paused=False)
        self.finish(i, DATA * 3)

    def test_rapid_part_changes(self):
        self.site.data = DATA * 3
        i = self.start_parts(8)
        for k in range(60):
            try:
                self.e.set_part(i, k % 8, **[{"paused": True}, {"first": True}, {"paused": False}][k % 3])
                self.e.set_part(i, (k * 5) % 8, paused=k % 2 == 0)
            except eng.Fatal:
                pass
            time.sleep(0.01)
        self.e.pause(i)
        self.e.resume(i)
        self.finish(i, DATA * 3)

    def test_retry_one_failed_part(self):
        i = self.add("/badpart-slow.bin")
        self.until(lambda: any(p["state"] == "failed" for p in self.parts()))
        bad = next(p for p in self.parts() if p["state"] == "failed")
        self.assertIn("403", bad["error"])
        self.assertEqual(self.status(i), "downloading", "the other parts carry on")
        self.site.broken = False
        self.e.retry_part(i, bad["n"])
        self.until(lambda: self.parts()[bad["n"]]["pos"] > bad["pos"], 3)
        self.finish(i)

    def test_retry_after_everything_else_finished(self):
        i = self.add("/badpart.bin")
        self.until(lambda: self.status(i) == "error")
        bad = [p for p in self.parts() if p["state"] == "failed"]
        self.assertTrue(bad)
        self.e.close()
        self.e = self.boot()
        self.assertEqual([p for p in self.parts() if p["state"] == "failed"], bad)
        self.site.broken = False
        self.site.ranges.clear()
        self.e.retry_part(i, bad[0]["n"])
        self.finish(i)
        self.assertGreaterEqual(min(self.site.ranges), len(DATA) // 2, "finished parts were kept")

    def test_missing_file(self):
        i = self.add("/missing.bin")
        self.until(lambda: self.status(i) == "error")
        self.assertIn("404", self.e.items[i]["error"])

    def test_names(self):
        a, b = self.add("/named"), self.add("/named")
        self.finish(a)
        self.finish(b)
        self.assertEqual(sorted(os.listdir(self.out)), ["_résumé (2).zip", "_résumé.zip"])
        self.assertEqual(eng.safe_name("../../etc/passwd"), "_.._etc_passwd")

    def test_cookies_do_not_follow_redirects_to_other_sites(self):
        self.finish(self.add("/away", headers={"Cookie": "secret=1"}))
        seen = dict(self.site.cookies)
        self.assertEqual(seen["/away"], "secret=1")
        self.assertIsNone(seen["/file.bin"])


class ReplaceLink(Base):
    OLD, NEW = "/slow.bin?token=old", "/slow.bin?token=new"

    def part_way(self, path=OLD, **kw):
        self.site.token = "old"
        i = self.add(path, **kw)
        self.until(lambda: self.done_bytes(i) > 2_000_000)
        return i

    def expire(self, i):
        self.site.token = "new"
        self.until(lambda: self.status(i) == "error")
        self.assertIn("expired", self.e.items[i]["error"])
        self.assertIn("press Replace link", self.e.items[i]["error"])

    def replace(self, i, path=NEW):
        self.e.replace_url(i, self.site.base + path)

    def refused(self, i, words, path=NEW):
        """The link is turned down and the download is exactly as it was."""
        before = json.dumps(self.e.items[i])
        with self.assertRaisesRegex(eng.Fatal, words):
            self.replace(i, path)
        self.assertEqual(json.dumps(self.e.items[i]), before)

    def test_expired_link_carries_on(self):
        i = self.part_way()
        self.expire(i)
        kept = self.done_bytes(i)
        places = {p for _, p, e in self.e.items[i]["segments"] if p < e}
        self.site.ranges.clear()
        self.replace(i)
        self.assertGreaterEqual(self.done_bytes(i), kept)
        self.finish(i)
        self.assertLessEqual(places, set(self.site.ranges), "every part carried on from its place")

    def test_while_running(self):
        i = self.part_way()
        self.site.expired = lambda path: False
        try:
            kept = self.done_bytes(i)
            self.replace(i)
            self.assertGreaterEqual(self.done_bytes(i), kept)
        finally:
            del self.site.expired
        self.site.token = "new"
        self.finish(i)

    def test_paused_stays_paused_and_survives_quit(self):
        i = self.part_way()
        self.e.pause(i)
        self.site.token = "new"
        kept = self.done_bytes(i)
        self.replace(i)
        self.e.close()
        self.e = self.boot()
        time.sleep(0.7)
        self.assertEqual((self.status(i), self.done_bytes(i)), ("paused", kept))
        self.e.resume(i)
        self.finish(i)

    def test_other_files_are_refused(self):
        i = self.part_way()
        self.expire(i)
        self.refused(i, "expired.$", self.OLD)          # no advice to do what was just tried
        self.refused(i, "isn't there", "/missing")
        self.refused(i, "can't resume", "/norange.bin")
        self.refused(i, "different file", "/empty.bin")
        self.refused(i, "web page", "/page-empty")
        self.site.etag = '"v2"'
        self.refused(i, "different file")
        self.site.etag, self.site.data = '"v1"', DATA[::-1]      # only the contents differ
        self.refused(i, "different file")
        self.site.down = True
        self.refused(i, "Couldn't reach")
        self.site.reset()
        self.replace(i)
        self.finish(i)

    def test_before_anything_was_saved(self):
        i = self.add(self.OLD)
        self.until(lambda: self.status(i) == "error")
        self.replace(i)
        self.finish(i)
        with self.assertRaisesRegex(eng.Fatal, "already finished"):
            self.replace(i)

    def test_link_that_expires_into_a_web_page(self):
        for page in ("signin", "page"):
            for path in ("/slow.bin", "/slow-norange.bin"):
                with self.subTest(page=page, path=path):
                    self.site.reset()
                    self.site.expired_page = page
                    i = self.part_way(path + "?token=old")
                    self.expire(i)
                    kept = self.done_bytes(i)
                    self.assertGreater(kept, 2_000_000)
                    self.e.resume(i)                     # the old link, which still can't work
                    self.until(lambda: self.status(i) == "error")
                    self.assertEqual(self.done_bytes(i), kept, "the page isn't saved over the file")
                    self.refused(i, "sign-in page|web page", path + "?token=older")
                    self.site.ranges.clear()
                    self.replace(i)                      # this one can resume, whatever the old did
                    self.finish(i)
                    self.assertNotIn(0, self.site.ranges, "nothing was downloaded twice")

    def test_sign_in_page_is_not_saved_as_the_file(self):
        self.site.expired_page, self.site.token = "signin", "new"
        i = self.add(self.OLD)
        self.until(lambda: self.status(i) == "error")
        self.assertIn("sign-in page", self.e.items[i]["error"])
        self.assertIn("press Replace link", self.e.items[i]["error"])
        self.assertEqual(os.listdir(self.out), [])
        self.refused(i, "sign-in page", "/slow.bin?token=older")
        self.replace(i)
        self.finish(i)
        self.finish(self.add("/signin/help"), b"<title>Sign in</title>" * 50)      # asked for directly

    def test_server_that_cannot_resume(self):
        new = "/slow-norange.bin?token=new"
        i = self.part_way("/slow-norange.bin?token=old")
        self.e.pause(i)
        self.site.token = "new"
        with self.assertRaises(eng.Fatal) as refused:
            self.replace(i, new)
        self.assertTrue(refused.exception.from_zero)
        self.refused(i, "start again from zero", new)
        self.e.replace_url(i, self.site.base + new, from_zero=True)
        self.assertEqual(self.done_bytes(i), 0)
        self.e.resume(i)
        self.finish(i)

    def test_cookies_stay_with_their_site(self):
        cookie = {"Cookie": "secret=1", "Referer": "http://a/", "User-Agent": "Me"}
        i = self.part_way(headers=dict(cookie))
        self.e.pause(i)
        self.site.token = "new"
        self.replace(i)
        self.assertEqual(self.e.items[i]["headers"], cookie)
        self.site.cookies.clear()
        self.e.replace_url(i, self.site.base.replace("127.0.0.1", "localhost") + self.NEW)
        self.assertEqual(self.e.items[i]["headers"], {"User-Agent": "Me"})
        self.assertEqual({c for _, c in self.site.cookies}, {None})
        self.e.resume(i)
        self.finish(i)


class Queue(Base):
    def running(self):
        return self.e.state()["running"]

    def test_parallel_limit(self):
        self.e.update_settings({"max_parallel": 2, "connections": 1})
        ids = [self.add("/slow%d.bin" % n) for n in range(5)]
        self.until(lambda: self.running() == 2)
        self.assertEqual(sum(self.status(i) == "queued" for i in ids), 3)
        self.e.update_settings({"max_parallel": 4})
        self.until(lambda: self.running() == 4)
        self.until(lambda: all(self.e.items[i]["resumable"] for i in ids[:4]))
        self.e.update_settings({"max_parallel": 1})
        self.until(lambda: self.running() == 1)
        self.assertEqual(self.status(ids[0]), "downloading")
        self.e.update_settings({"max_parallel": 10, "connections": 99})
        self.assertEqual(self.e.settings["connections"], 16)
        for i in ids:
            self.finish(i)

    def test_keep_awake_can_be_turned_off(self):
        asked = []
        self.e._keep_awake = asked.append
        i = self.add("/slow.bin")
        self.until(lambda: self.running() == 1 and asked and asked[-1])
        self.e.update_settings({"keep_awake": False})
        self.until(lambda: not asked[-1])
        self.assertEqual(self.running(), 1, "the download carries on")
        self.assertRaises(eng.Fatal, self.e.update_settings, {"keep_awake": "no"})
        self.e.update_settings({"keep_awake": True})
        self.until(lambda: asked[-1])
        self.finish(i)

    def test_priority(self):
        self.e.update_settings({"max_parallel": 1})
        first = self.add("/slow.bin")
        self.until(lambda: self.running() == 1)
        low, high = self.add("/a-slow.bin", priority=2), self.add("/b-slow.bin", priority=0)
        self.e.delete(first)
        self.until(lambda: self.status(high) == "downloading")
        self.assertEqual(self.status(low), "queued")

    def test_schedule(self):
        i = self.add("/file.bin", start_at=time.time() + 0.8)
        time.sleep(0.3)
        self.assertEqual(self.e.state()["items"][0]["status"], "scheduled")
        self.finish(i)

    def test_speed_limit(self):
        self.e.update_settings({"speed_limit_kb": 2000})
        self.add("/a.bin")
        self.add("/b.bin")
        time.sleep(1.5)
        got = sum(x["done"] for x in self.e.state()["items"])
        self.assertLess(got, 2000 * 1024 * 2.1)
        self.assertGreater(got, 2000 * 1024 * 0.8)

    def test_finished_since(self):
        start = time.time()
        i = self.add("/file.bin")
        self.assertEqual(self.e.finished_since(start), 0)
        self.finish(i)
        self.assertEqual(self.e.finished_since(start), 1)
        self.assertEqual(self.e.finished_since(time.time()), 0)
        self.e.delete(i)
        self.assertEqual(self.e.finished_since(start), 0)

    def test_history_and_delete(self):
        i = self.add("/file.bin")
        self.finish(i)
        self.assertTrue(self.e.history("FILE")[0]["exists"])
        self.assertEqual(self.e.history("nothing"), [])
        self.e.close()
        self.e = self.boot()
        self.assertEqual(len(self.e.history()), 1)
        self.e.delete(i)
        self.assertEqual(self.e.history(), [])
        self.assertEqual(os.listdir(self.out), ["file.bin"], "the file must be kept")
        self.site.fast = False
        j = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(j) > 1_000_000)
        self.e.delete(j)
        time.sleep(0.3)
        self.assertEqual(os.listdir(self.out), ["file.bin"], "partial file must go")


class Rename(Base):
    def test_while_downloading(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 1_000_000)
        self.e.rename(i, "holiday/video")
        self.assertEqual(self.e.items[i]["name"], "holiday_video.bin")
        self.assertEqual(self.status(i), "downloading")
        self.assertEqual(os.listdir(self.out), ["holiday_video.bin.haulpart"])
        # A new download with the old name must not be given the first one's part file.
        j = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(j) > 0)
        self.assertNotEqual(self.e.items[i]["part"], self.e.items[j]["part"])
        self.finish(i)
        self.finish(j)
        self.assertEqual(sorted(os.listdir(self.out)), ["holiday_video.bin", "slow.bin"])

    def test_before_the_start_and_across_a_restart(self):
        i = self.add("/named", start_at=time.time() + 3600)
        self.e.rename(i, "mine.zip")
        self.e.close()
        self.e = self.boot()
        self.e.resume(i)
        self.finish(i)
        self.assertEqual(os.listdir(self.out), ["mine.zip"])

    def test_paused_then_resumed(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 1_000_000)
        self.e.pause(i)
        kept = self.done_bytes(i)
        self.e.rename(i, "later.bin")
        self.assertEqual(self.done_bytes(i), kept)
        self.assertEqual(os.listdir(self.out), ["later.bin.haulpart"])
        self.e.resume(i)
        self.finish(i)
        self.assertEqual(os.listdir(self.out), ["later.bin"])

    def paused(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 1_000_000)
        self.e.pause(i)
        return i

    def test_just_as_the_file_is_opened(self):
        i = self.paused()
        kept, real, renames = self.done_bytes(i), eng.open_part, []

        def slow_open(path):
            if not renames:
                t = threading.Thread(target=self.e.rename, args=(i, "new.bin"))
                renames.append(t)
                t.start()
                t.join(0.5)                # long enough to get in between, if it can
            return real(path)

        with mock.patch.object(eng, "open_part", slow_open):
            self.e.resume(i)
            self.until(lambda: self.done_bytes(i) > kept)
        renames[0].join()
        self.assertEqual(os.listdir(self.out), ["new.bin.haulpart"])
        self.finish(i)
        self.assertEqual(os.listdir(self.out), ["new.bin"])

    def test_quitting_partway_keeps_progress(self):
        i, real = self.paused(), os.rename
        kept = self.done_bytes(i)
        places = {p for _, p, e in self.e.items[i]["segments"] if p < e}
        for moved in (False, True):
            def crash(a, b):
                if moved:
                    real(a, b)
                raise KeyboardInterrupt

            name = "moved-%s.bin" % moved
            with mock.patch.object(eng.os, "rename", crash):
                self.assertRaises(KeyboardInterrupt, self.e.rename, i, name)
            self.e.close()
            self.e = self.boot()
            self.assertEqual(self.done_bytes(i), kept)
            self.assertEqual(os.listdir(self.out), [name + eng.PART_SUFFIX])
        self.site.ranges.clear()
        self.e.resume(i)
        self.finish(i)
        self.assertLessEqual(places, set(self.site.ranges), "every part carried on from its place")
        self.assertEqual(os.listdir(self.out), [name])

    def test_unfinished_file_that_cannot_be_renamed(self):
        i = self.paused()
        stray = os.path.join(self.out, "taken.bin" + eng.PART_SUFFIX)
        with open(stray, "w") as f:
            f.write("mine")
        self.assertRaises(eng.Fatal, self.e.rename, i, "taken.bin")
        with mock.patch.object(eng.os, "rename", side_effect=PermissionError(13, "Permission denied")):
            self.assertRaises(eng.Fatal, self.e.rename, i, "other.bin")
        self.assertEqual(self.e.items[i]["name"], "slow.bin")
        self.e.rename(i, "Slow.bin")        # only the capitals change
        with open(stray) as f:
            self.assertEqual(f.read(), "mine")
        self.assertEqual(sorted(os.listdir(self.out)), ["Slow.bin.haulpart", "taken.bin.haulpart"])

    def test_file_that_appears_while_downloading_is_kept(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 1_000_000)
        self.e.rename(i, "film.bin")
        with open(os.path.join(self.out, "film.bin"), "w") as f:
            f.write("mine")
        self.finish(i)
        self.assertEqual(self.e.items[i]["name"], "film (2).bin")
        with open(os.path.join(self.out, "film.bin")) as f:
            self.assertEqual(f.read(), "mine")

    def test_finished_file_and_clashes(self):
        i = self.add("/file.bin")
        self.finish(i)
        with open(os.path.join(self.out, "other.bin"), "w") as f:
            f.write("mine")
        for bad in ("other.bin", "other", "", "   ", None):
            self.assertRaises(eng.Fatal, self.e.rename, i, bad)
        self.e.rename(i, "File.bin")
        self.e.rename(i, "new.bin")
        self.finish(i)
        self.assertEqual(sorted(os.listdir(self.out)), ["new.bin", "other.bin"])
        with open(os.path.join(self.out, "other.bin")) as f:
            self.assertEqual(f.read(), "mine")
        os.unlink(os.path.join(self.out, "new.bin"))
        self.assertRaises(eng.Fatal, self.e.rename, i, "gone.bin")


class Api(Base):
    def setUp(self):
        super().setUp()
        probe = ThreadingHTTPServer(("127.0.0.1", 0), SiteHandler)
        self.port = probe.server_port
        probe.server_close()
        self.srv = make_server(self.e, "T" * 40, self.port, self.tmp.name)
        threading.Thread(target=self.srv.serve_forever, args=(0.02,), daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def call(self, path, body=None, token="T" * 40, host=None):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path),
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Haul-Token": token})
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_access_control(self):
        self.assertEqual(self.call("/api/state")[0], 200)
        self.assertEqual(self.call("/api/state", token="wrong")[0], 401)
        self.assertEqual(self.call("/api/add", {"urls": ["http://x"]}, token="")[0], 401)
        self.assertEqual(self.call("/", host="evil.example")[0], 403)
        self.assertEqual(self.call("/../engine.py")[0], 404)
        self.assertEqual(self.call("/api/add", {"urls": ["file:///etc/passwd"]})[0], 400)

    def test_theme_is_saved_and_in_the_page(self):
        self.assertIn(b'data-choice="system"', self.call("/")[1])
        self.assertEqual(self.call("/api/settings", {"theme": "purple"})[0], 400)
        self.assertEqual(self.call("/api/settings", {"theme": "dark"})[0], 200)
        self.assertIn(b'data-choice="dark"', self.call("/")[1])
        self.assertEqual(self.call("/theme.js")[0], 200)
        self.e.close()
        self.e = self.boot()
        self.assertEqual(self.e.settings["theme"], "dark")

    def test_rename(self):
        i = self.add("/file.bin")
        self.finish(i)
        self.assertEqual(self.call("/api/item/%s/rename" % i, {"name": "a.bin"})[0], 200)
        self.assertEqual(self.call("/api/item/%s/rename" % i, {"name": ""})[0], 400)
        self.assertEqual(os.listdir(self.out), ["a.bin"])

    def test_replace_link(self):
        i = self.add("/file.bin?token=old")
        self.until(lambda: self.status(i) == "error")
        call = lambda url: self.call("/api/item/%s/replace_url" % i, {"url": url})[0]
        self.assertEqual([call(""), call("ftp://a/b"), call(None)], [400] * 3)
        self.assertEqual(call(self.site.base + "/file.bin?token=new"), 200)
        self.finish(i)

    def test_version_is_shown_in_the_app_and_extension(self):
        about = json.loads(self.call("/api/state")[1])["about"]
        self.assertEqual(about, {"version": "", "time": None, "released": False}, "from source")
        made = {"version": "1.4.2", "time": 1798000000, "released": True}
        path = os.path.join(self.tmp.name, "build.json")
        with open(path, "w") as f:
            json.dump(made, f)
        self.assertEqual(haul.read_about(path), made)
        self.assertEqual(app.title(made), "Download Manager 1.4.2")
        self.assertEqual(app.title(about), "Download Manager (development copy)")
        with mock.patch.object(app, "DATA", self.tmp.name), mock.patch.object(app, "ABOUT", made):
            app.write_extension("T" * 40)
        with open(os.path.join(self.tmp.name, "extension", "manifest.json")) as f:
            manifest = json.load(f)
        self.assertEqual((manifest["version"], manifest["name"]), ("1.4.2", "Download Manager"))
        with open(os.path.join(self.tmp.name, "extension", "config.js")) as f:
            self.assertIn(json.dumps(made), f.read())

    def test_extension_button_shows_the_folder_itself(self):
        with mock.patch("haul.server.reveal", return_value=None) as reveal:
            self.assertEqual(self.call("/api/reveal_extension", {})[0], 200)
        reveal.assert_called_once_with(self.tmp.name)

    def test_handoff(self):
        good = {"url": self.site.base + "/file.bin", "size": len(DATA), "mime": "x/y",
                "headers": {"Cookie": "a=1", "Host": "evil"}}
        self.assertEqual(self.call("/api/handoff", dict(good, size=5))[0], 400)
        self.assertEqual(self.call("/api/handoff", dict(good, url=self.site.base + "/page"))[0], 400)
        self.assertEqual(self.e.state()["items"], [])
        code, body = self.call("/api/handoff", good)
        self.assertEqual(code, 200)
        self.finish(json.loads(body)["id"])
        self.assertTrue(all(c == "a=1" for p, c in self.site.cookies if p == "/file.bin"))


class SuitedToWindows(unittest.TestCase):
    """Parts of Windows support that can be tested anywhere."""

    def test_names_windows_forbids(self):
        for name, safe in (
                ('what? "a*b" <c>|d.zip', "what_ _a_b_ _c__d.zip"), ("C:\\x/y.txt", "C__x_y.txt"),
                ("report. . ", "report"), ("a.zip.", "a.zip"), ("...", "download"),
                ("CON", "_CON"), ("nul.tar.gz", "_nul.tar.gz"), ("com1 .txt", "_com1.txt"),
                ("LPT\u00b9.pdf", "_LPT\u00b9.pdf"), ("console.log", "console.log"),
                ("com10.txt", "com10.txt"), ("r\u00e9sum\u00e9.zip", "r\u00e9sum\u00e9.zip")):
            self.assertEqual(eng.safe_name(name, for_windows=True), safe)
            self.assertEqual(eng.safe_name(safe, for_windows=True), safe, "nothing left to change")
        self.assertEqual(eng.safe_name('a?"b.zip.', for_windows=False), 'a?"b.zip.')

    def wording(self, words):
        files = [os.path.join(app.ROOT, *p) for p in (
            ("haul", "web", "index.html"), ("haul", "web", "app.js"),
            ("extension", "popup.js"), ("extension", "manifest.json"))]
        text = b""
        for path in files:
            with open(path, "rb") as f:
                text += f.read()
        for mac, _ in words:
            self.assertIn(mac, text, "the wording changed, so change these words too")
        self.assertEqual(server.suit_system(text, ()), text)
        self.assertIsNone(re.search(rb"\bMac\b|macOS|Finder|to Bin",
                                    server.suit_system(text, words)))

    def test_wording(self):
        self.wording(server.WINDOWS_WORDS)

    def test_wording_on_linux(self):
        self.wording(server.LINUX_WORDS)

    def test_writing_without_pwrite(self):
        with tempfile.TemporaryFile() as f, mock.patch.object(eng, "os", mock.Mock(
                spec=["lseek", "write", "SEEK_SET"], lseek=os.lseek, write=os.write,
                SEEK_SET=os.SEEK_SET)):
            eng.write_at(f.fileno(), b"end", 7)
            eng.write_at(f.fileno(), memoryview(b"start"), 0)
            f.seek(0)
            self.assertEqual(f.read(), b"start\0\0end")


@unittest.skipUnless(eng.WINDOWS, "needs Windows")
class OnWindows(Base):
    def test_part_file_is_binary_sparse_and_can_be_renamed_while_open(self):
        old, new = (os.path.join(self.out, n) for n in ("a.haulpart", "b.haulpart"))
        fd = eng.open_part(old)
        try:
            eng.write_at(fd, b"1\n2\r\n\x1a3", 3_000_000)
            eng.move(old, new)
            eng.write_at(fd, b"start", 0)
        finally:
            os.close(fd)
        with open(new, "rb") as f:
            data = f.read()
        self.assertEqual((data[:5], data[3_000_000:]), (b"start", b"1\n2\r\n\x1a3"))
        self.assertTrue(os.stat(new).st_file_attributes & 0x200, "sparse")
        with self.assertRaises(FileNotFoundError):
            eng.open_part(os.path.join(self.out, "missing", "a.haulpart"))

    def test_waits_for_a_virus_scanner(self):
        i = self.add("/file.bin")
        self.finish(i)
        path = self.e.items[i]["path"]
        held = open(path, "rb")
        threading.Timer(0.3, held.close).start()
        self.e.rename(i, "after.bin")
        self.assertEqual(os.listdir(self.out), ["after.bin"])

    def test_file_held_by_another_program(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 1_000_000)
        with open(self.e.items[i]["part"], "rb"):
            with self.assertRaisesRegex(eng.Fatal, "using slow.bin.haulpart"):
                self.e.delete(i)
            self.assertEqual(self.status(i), "stopped")
            kept = self.done_bytes(i)
            self.assertGreater(kept, 1_000_000)
        self.e.resume(i)
        self.finish(i)

    def test_finishing_a_file_held_by_another_program(self):
        i = self.add("/slow.bin")
        self.until(lambda: self.done_bytes(i) > 1_000_000)
        with open(self.e.items[i]["part"], "rb"):
            self.site.fast = True
            self.until(lambda: self.status(i) == "error")
            self.assertIn("another process", self.e.items[i]["error"])
        self.site.ranges.clear()
        self.e.resume(i)
        self.finish(i)
        self.assertEqual(self.site.ranges, [], "nothing was downloaded twice")

    def test_folders_that_differ_only_in_capitals(self):
        self.e.update_settings({"max_parallel": 2})
        a = self.add("/slow.bin")
        b = self.add("/slow.bin", folder=self.out.upper())
        self.until(lambda: self.done_bytes(a) and self.done_bytes(b))
        self.assertNotEqual(self.e.items[a]["name"], self.e.items[b]["name"])
        self.finish(a)
        self.finish(b)

    def test_finished_file_is_marked_and_can_go_to_the_recycle_bin(self):
        i = self.add("/file.bin")
        self.finish(i)
        path = self.e.items[i]["path"]

        def marked():
            try:
                with open(path + ":Zone.Identifier") as f:
                    return "ZoneId=3" in f.read()
            except OSError:
                return False

        self.until(marked, 5)
        self.e.delete(i, bin_file=True)
        self.assertEqual((os.listdir(self.out), self.e.history()), ([], []))

    def test_no_recycle_bin_keeps_the_file(self):
        i = self.add("/file.bin")
        self.finish(i)
        with mock.patch.object(eng.windows, "drive_type", return_value=2):
            with self.assertRaisesRegex(eng.Fatal, "no Recycle Bin"):
                self.e.delete(i, bin_file=True)
        self.assertEqual((os.listdir(self.out), len(self.e.history())), (["file.bin"], 1))

    def test_stays_awake(self):
        with mock.patch.object(eng.windows, "execution_state") as asked:
            i = self.add("/slow.bin")
            self.until(lambda: asked.call_args == mock.call(0x80000001))
            self.finish(i)
            self.until(lambda: asked.call_args == mock.call(0x80000000))

    def test_downloads_folder(self):
        self.assertTrue(os.path.isabs(eng.windows.downloads_folder()))
        self.assertTrue(eng.windows.downloads_folder().endswith("Downloads"))

    def test_port_cannot_be_shared(self):
        first = make_server(self.e, "T" * 40, 0, self.tmp.name)
        port = first.server_port
        try:
            with mock.patch.object(app, "PORT", port):
                self.assertFalse(app.port_is_free())
            with self.assertRaises(OSError):
                make_server(self.e, "T" * 40, port, self.tmp.name)
        finally:
            first.server_close()
        with mock.patch.object(app, "PORT", port):
            self.assertTrue(app.port_is_free())

    def press(self, button):
        """Open the folder dialog, press a button in it, and return what it gave."""
        user32, got = eng.windows.user32, []
        ask = threading.Thread(daemon=True, target=lambda: got.append(
            server.choose_folder(self.out)))
        ask.start()
        find = eng.windows.declare(user32, "FindWindowW", ctypes.c_void_p, ctypes.c_wchar_p,
                                   ctypes.c_wchar_p)
        self.until(lambda: find("#32770", "Save downloads in"))
        time.sleep(1)
        user32.PostMessageW(ctypes.c_void_p(find("#32770", "Save downloads in")), 0x111, button, None)
        ask.join(10)
        self.assertFalse(ask.is_alive())
        return got[0]

    def test_choosing_a_folder(self):
        self.assertIsNone(self.press(2), "cancelled")
        self.assertTrue(os.path.samefile(self.press(1), self.out))


@unittest.skipUnless(eng.LINUX, "needs Linux")
class OnLinux(Base):
    def test_downloads_folder(self):
        home = os.path.expanduser("~")
        for line, folder in (
                ('XDG_DOWNLOAD_DIR="$HOME/T\u00e9l\u00e9chargements"', home + "/T\u00e9l\u00e9chargements"),
                ('XDG_DOWNLOAD_DIR="/big/My \\"files\\""', '/big/My "files"'),
                ('XDG_DOWNLOAD_DIR="$HOME/"', home + "/Downloads"),
                ('#XDG_DOWNLOAD_DIR="/no"', home + "/Downloads")):
            with open(os.path.join(self.tmp.name, "user-dirs.dirs"), "w", encoding="utf-8") as f:
                f.write('XDG_MUSIC_DIR="$HOME/Music"\n' + line + "\n")
            with mock.patch.dict(os.environ, XDG_CONFIG_HOME=self.tmp.name):
                self.assertEqual(eng.linux.downloads_folder(), folder)
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=self.tmp.name + "/missing"):
            self.assertEqual(eng.linux.downloads_folder(), home + "/Downloads")

    def test_other_programs_do_not_get_the_appimage_libraries(self):
        before = {"PATH": "/bin", "LD_LIBRARY_PATH": "/tmp/app/lib", "LD_LIBRARY_PATH_ORIG": "/mine",
                  "QT_PLUGIN_PATH": "/tmp/app/plugins", "APPDIR": "/tmp"}
        with mock.patch.multiple(eng.linux, BUNDLE="/tmp/app", BEFORE=before):
            self.assertEqual(eng.linux.outside(), {"PATH": "/bin", "LD_LIBRARY_PATH": "/mine"})

    def test_file_stays_if_it_cannot_go_to_the_trash(self):
        i = self.add("/file.bin")
        self.finish(i)
        for code in (1, None):
            with mock.patch.object(eng.linux, "run", return_value=code):
                with self.assertRaisesRegex(eng.Fatal, "couldn't be moved to the Trash"):
                    self.e.delete(i, bin_file=True)
        self.assertEqual((os.listdir(self.out), len(self.e.history())), (["file.bin"], 1))

    @unittest.skipUnless(shutil.which("gio"), "needs gio")
    def test_trash(self):
        # In the home folder, as other places such as /tmp may have no Trash.
        with tempfile.TemporaryDirectory(dir=os.path.expanduser("~")) as home:
            with mock.patch.dict(eng.linux.BEFORE, XDG_DATA_HOME=home):
                path = os.path.join(home, "-a, b.bin")
                with open(path, "w") as f:
                    f.write("kept")
                self.assertTrue(eng.linux.trash(path))
                self.assertFalse(os.path.exists(path))
                with open(os.path.join(home, "Trash", "files", "-a, b.bin")) as f:
                    self.assertEqual(f.read(), "kept")

    def test_stays_awake_only_while_downloading(self):
        with mock.patch.object(eng.linux, "keep_awake") as asked:
            i = self.add("/slow.bin")
            self.until(lambda: asked.called)
            self.finish(i)
            self.until(lambda: asked.return_value.terminate.called)
        self.assertEqual(asked.call_count, 1)

    def test_no_desktop_tools(self):
        with mock.patch.dict(eng.linux.BEFORE, PATH="/missing"), \
                mock.patch.dict(os.environ, PATH="/missing"):
            self.assertIsNone(eng.linux.keep_awake())
            self.assertFalse(eng.linux.open_with_default("/x"))
            eng.linux.notify("Download finished", "<a>.zip")
            eng.linux.reveal("/x")


class MenuBar(unittest.TestCase):
    def state(self, *items, speed=0):
        return {"speed": speed, "items": [
            {"name": n, "status": s, "done": d, "size": t} for n, s, d, t in items]}

    def test_nothing_downloading(self):
        beside, lines, filled = menubar.summary(self.state())
        self.assertEqual((beside, filled), ("", None))
        self.assertEqual([t for t in lines if t], ["Nothing downloading"])

    def test_progress(self):
        beside, lines, filled = menubar.summary(self.state(
            ("a.zip", "paused", 500, 1000), ("b.zip", "downloading", 250000, 1000000),
            ("c.zip", "error", 0, None), ("d.zip", "downloading", 1250000, 2000000),
            ("e.zip", "queued", 0, None), speed=46700000))
        self.assertEqual((beside, filled), ("46.7 MB/s", 50))
        self.assertEqual(lines, ["46.7 MB/s, 2 downloading", "1.5 MB of 3.0 MB downloaded",
                                 "b.zip  25%", "d.zip  62%", "c.zip  Failed",
                                 "2 more in Download Manager"])

    def test_unknown_size_and_long_name(self):
        _, lines, filled = menubar.summary(self.state(("x" * 90 + ".zip", "downloading", 999, None)))
        self.assertEqual((lines[1], filled), ("999 bytes downloaded", 0))
        self.assertTrue(lines[2].strip().endswith(".zip"))
        self.assertLess(len(lines[2]), 45)


if __name__ == "__main__":
    unittest.main()
