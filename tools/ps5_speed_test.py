#!/usr/bin/env python3
"""Measure how fast this Mac can send files to a PS5 over FTP.

    python3 tools/ps5_speed_test.py

It asks for the address you use in FileZilla, uploads made-up files into a new
folder of its own, times them, then deletes that folder. Nothing else on the
console is changed. Close FileZilla first, or the two will share the connection.
"""
import argparse
import ftplib
import getpass
import io
import os
import re
import subprocess
import sys
import threading
import time

BLOCK = 256 * 1024
SMALL = 64 * 1024
MB = 1_000_000


class Data(io.RawIOBase):
    """A file of a given size made from one random block, so nothing is read from disk."""
    block = os.urandom(BLOCK)

    def __init__(self, size):
        self.left = size

    def read(self, n=-1):
        n = min(self.left, BLOCK if n < 0 else n)
        self.left -= n
        return self.block[:n]


def connect(where):
    ftp = ftplib.FTP(timeout=30)
    ftp.connect(where.host, where.port)
    ftp.login(where.user, where.password)
    ftp.voidcmd("TYPE I")
    return ftp


def run(where, folder, names, size, lanes, made):
    """Upload names (each of size bytes) over a number of connections. Returns seconds."""
    links = []
    try:
        for _ in range(min(lanes, len(names))):
            links.append(connect(where))
    except (OSError, EOFError, ftplib.Error) as e:
        for f in links:
            f.close()
        raise RuntimeError("only %d of %d connections were accepted (%s)" % (len(links), lanes, e))
    todo, lock, errors = list(reversed(names)), threading.Lock(), []

    def lane(ftp):
        while not errors:
            with lock:
                if not todo:
                    return
                name = todo.pop()
                made.add(name)
            try:
                ftp.storbinary("STOR %s/%s" % (folder, name), Data(size), BLOCK)
            except (OSError, EOFError, ftplib.Error) as e:
                errors.append(e)

    threads = [threading.Thread(target=lane, args=(f,), daemon=True) for f in links]
    began = time.monotonic()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    took = time.monotonic() - began
    try:
        if errors:
            raise RuntimeError("the upload stopped: %s" % errors[0])
        links[0].voidcmd("TYPE I")
        try:
            got = links[0].size("%s/%s" % (folder, names[-1]))
        except ftplib.error_perm:
            got = None                   # server has no SIZE command
        if got is not None and got != size:
            raise RuntimeError("a file arrived with the wrong size (%s, not %s)" % (got, size))
    finally:
        for f in links:
            f.close()
    return took


def clean(where, folder, made):
    """Delete the files this test made, and nothing else."""
    if not made:
        return
    ftp = connect(where)
    for name in sorted(made):
        try:
            ftp.delete("%s/%s" % (folder, name))
        except ftplib.error_perm:
            continue                     # it never arrived
        made.discard(name)
    made.clear()
    ftp.close()


def wifi_rate():
    """The Mac's own Wi-Fi link speed in Mbit/s, if it is on Wi-Fi."""
    try:
        out = subprocess.run(["/usr/sbin/system_profiler", "SPAirPortDataType"],
                             capture_output=True, text=True, timeout=20).stdout
        now = out.split("Current Network Information:", 1)[1]
        rate = re.search(r"Transmit Rate:\s*(\d+)", now)
        channel = re.search(r"Channel:\s*(.+)", now)
        return int(rate[1]), channel[1].strip() if channel else ""
    except (OSError, IndexError, TypeError, subprocess.SubprocessError):
        return None


def ask():
    p = argparse.ArgumentParser(description="Measure FTP upload speed to a PS5.")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--user")
    p.add_argument("--folder", default="/data", help="existing folder to test in (default /data)")
    p.add_argument("--filezilla", type=float, default=12, help="your FileZilla speed in MB/s")
    p.add_argument("--mb", type=int, default=160, help="megabytes to send in each large-file test")
    a = p.parse_args()
    if not a.host:
        print("Use the same details as in FileZilla.")
        a.host = input("Host: ").strip()
        a.port = a.port or int(input("Port: ").strip() or 21)
        a.user = a.user if a.user is not None else input("Username (Return for none): ").strip()
    a.port = a.port or 21
    a.host = a.host.split("//")[-1].strip("/")
    a.password = getpass.getpass("Password: ") if a.user and a.user != "anonymous" else ""
    a.user = a.user or "anonymous"
    a.folder = a.folder.rstrip("/")
    return a


def main():
    where = ask()
    try:
        ftp = connect(where)
    except ftplib.Error as e:
        sys.exit("The server refused the sign-in: %s" % e)
    except (OSError, EOFError) as e:
        sys.exit("Couldn't connect to %s port %d: %s\nCheck that the FTP server is running on the PS5 and "
                 "that FileZilla can connect. If macOS asks to let Terminal find devices on your "
                 "local network, allow it (System Settings, Privacy & Security, Local Network)."
                 % (where.host, where.port, e))
    print("\nServer: %s" % (ftp.getwelcome() or "gives no name").replace("\n", " ")[:150])
    try:
        features = ftp.sendcmd("FEAT")
        print("Supports: %s" % ", ".join(x.strip() for x in features.splitlines()[1:-1]))
    except (ftplib.Error, OSError):
        print("Supports: the server doesn't say")
    wifi = wifi_rate()
    if wifi:
        print("Mac Wi-Fi link: %d Mbit/s, channel %s" % wifi)
    folder = "%s/haul-speed-test-%d" % (where.folder, time.time())
    try:
        ftp.mkd(folder)
    except ftplib.Error as e:
        sys.exit("Couldn't make a test folder in %s: %s\nTry another one, for example: --folder /mnt/usb0"
                 % (where.folder, e))
    ftp.close()

    made, big, small = set(), {}, {}
    try:
        print("\nLarge files, %d MB in each test" % where.mb)
        for lanes in (1, 2, 4, 8, 10):
            size = where.mb * MB // lanes
            try:
                took = run(where, folder, ["big-%d-%d" % (lanes, n) for n in range(lanes)], size, lanes, made)
                big[lanes] = size * lanes / MB / took
                print("  %2d at once: %6.1f MB/s" % (lanes, big[lanes]), flush=True)
            except RuntimeError as e:
                print("  %2d at once: %s" % (lanes, e), flush=True)
            clean(where, folder, made)
        print("\nSmall files, 200 files of 64 KB in each test")
        for lanes in (1, 4, 10):
            try:
                took = run(where, folder, ["small-%d-%d" % (lanes, n) for n in range(200)], SMALL, lanes, made)
                small[lanes] = 200 / took
                print("  %2d at once: %6.1f files a second (%.1f MB/s)"
                      % (lanes, small[lanes], small[lanes] * SMALL / MB), flush=True)
            except RuntimeError as e:
                print("  %2d at once: %s" % (lanes, e), flush=True)
            clean(where, folder, made)
    except KeyboardInterrupt:
        print("\nStopped. Tidying up.")
    finally:
        try:
            clean(where, folder, made)
            ftp = connect(where)
            ftp.rmd(folder)
            ftp.close()
            print("\nThe test folder has been removed.")
        except (OSError, EOFError, ftplib.Error) as e:
            print("\nCouldn't remove the test folder %s (%s). You can delete it in FileZilla." % (folder, e))
    if big:
        verdict(big, small, where.filezilla, wifi)


def verdict(big, small, filezilla, wifi):
    lanes = max(big, key=big.get)
    best = big[lanes]
    print("\nResult")
    print("  Best large-file speed: %.1f MB/s with %d at once. FileZilla: about %.0f MB/s." % (best, lanes, filezilla))
    if best >= filezilla * 1.2:
        print("  A faster uploader looks worth building: about %d%% quicker." % round((best / filezilla - 1) * 100))
    else:
        print("  A new uploader wouldn't speed up large files. FileZilla is already near the limit.")
    if 1 in big and best < big[1] * 1.2:
        print("  One connection does nearly as well as several, so the network or the PS5 is the limit.")
    if 10 <= best <= 12.5:
        print("  This is about the most a 100 Mbit/s link can carry. Look for an old cable, a router port\n"
              "  or an adapter limited to 100 Mbit/s, or a 2.4 GHz Wi-Fi connection.")
    if small.get(1) and small.get(10):
        gain = small[10] / small[1]
        print("  Small files: 10 at once is %.1f times as fast as 1." % gain if gain >= 1.2
              else "  Small files: sending 10 at once is no faster than 1.")
    print("\nCopy everything from 'Server:' down and paste it into the chat.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")
    except OSError as e:
        sys.exit("The connection was lost: %s" % e)
