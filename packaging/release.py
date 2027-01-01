#!/usr/bin/env python3
"""Works out the next version number and writes the release notes.

    python3 packaging/release.py version minor    print the next version, such as 1.1.0
    python3 packaging/release.py notes 1.1.0 APP  print the notes for it, for the built APP

The next version follows the newest release. From 1.2.3, major gives 2.0.0, minor
gives 1.3.0 and patch gives 1.2.4.
Nothing is printed by "version" if the current commit has already been released.
"""
import os
import plistlib
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUMPS = ("major", "minor", "patch")
TAG = re.compile(r"\s*\[(%s)\]" % "|".join(BUMPS), re.I)
TRAILER = re.compile(r"^(co-authored-by|signed-off-by):|generated with \[claude code\]", re.I)


def git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), check=True,
                          stdout=subprocess.PIPE, encoding="utf-8").stdout


def releases(root, *args):
    """Released versions as tuples of numbers, oldest first."""
    found = [re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", t)
             for t in git(root, "tag", "--list", *args).split()]
    return sorted(tuple(int(n) for n in m.groups()) for m in found if m)


def next_version(root, bump):
    if releases(root, "--points-at", "HEAD"):
        return ""
    done = releases(root)
    if not done:
        return "1.0.0"
    major, minor, patch = done[-1]
    return "%d.%d.%d" % {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0),
                         "patch": (major, minor, patch + 1)}[bump]


def changes(root):
    """Each commit since the last release: its title as a heading, then its details."""
    past = releases(root, "--merged", "HEAD")
    span = ["v%d.%d.%d..HEAD" % past[-1]] if past else ["HEAD"]
    out = []
    for entry in git(root, "log", "--no-merges", "--format=%s%n%b%x00", *span).split("\0"):
        lines = [x.rstrip() for x in entry.strip().splitlines() if not TRAILER.search(x)]
        if lines:
            title = TAG.sub("", lines[0]).strip()
            out.append(("### %s\n\n%s" % (title, "\n".join(lines[1:]).strip())).strip())
    return "\n\n".join(out) or "No code changes since the last release."


def notes(root, version, oldest_macos, notarised):
    text = "## What's new\n\n%s\n\n## Install\n\n### Mac\n\n" % changes(root)
    text += ("Download `Download-Manager-%s-arm64.dmg` below, open it and drag Download Manager to Applications. "
             "If you're updating, quit Download Manager first. Your downloads and settings are kept.\n\n"
             "Works on Macs with Apple silicon (M1 or later) and macOS %s or later.\n"
             % (version, oldest_macos))
    if not notarised:
        text += ("\nApple hasn't checked this app, so macOS blocks it the first time. Try to open "
                 "it once, then go to System Settings, Privacy & Security, and click Open Anyway.\n")
    text += ("\n### Windows\n\nDownload one of these below and open it:\n\n"
             "- `Download-Manager-%s-setup.exe` installs the app and adds it to the Start menu. This suits "
             "most people. To update, run the new one.\n"
             "- `Download-Manager-%s-portable.exe` is the app itself, with nothing to install. Keep it "
             "anywhere. It takes a few seconds longer to open. To update, quit Download Manager and "
             "replace the file.\n\n"
             "Both keep your downloads and settings when you update.\n\n"
             "Works on 64-bit Windows 10 and 11.\n\n"
             "They aren't signed, so Windows shows \"Windows protected your PC\" the first time. Click "
             "More info, then Run anyway.\n" % (version, version))
    text += ("\n### Linux\n\nDownload one of these below:\n\n"
             "- `Download-Manager-%s.deb` is for Ubuntu 22.04, Debian 12, Linux Mint 21 and later. Open it "
             "with your software app, or run `sudo apt install ./Download-Manager-%s.deb` in its folder. "
             "To update, quit Download Manager and install the new one.\n"
             "- `Download-Manager-%s-x86_64.AppImage` is for other systems with a 64-bit Intel or AMD "
             "processor, and needs no installing. In the file's properties, allow it to run as a "
             "program, then open it. To update, quit Download Manager and replace the file.\n\n"
             "Both keep your downloads and settings when you update.\n" % (version, version, version))
    return text


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "version" and sys.argv[2] in BUMPS:
        print(next_version(ROOT, sys.argv[2]))
    elif len(sys.argv) == 4 and sys.argv[1] == "notes":
        with open(os.path.join(sys.argv[3], "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        print(notes(ROOT, sys.argv[2], info["LSMinimumSystemVersion"],
                    bool(os.environ.get("HAUL_NOTARY_PROFILE"))))
    else:
        sys.exit(__doc__)
