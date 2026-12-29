#!/usr/bin/env python3
"""Works out the next version number and writes the release notes.

    python3 packaging/release.py version          print the next version, such as 1.0.3
    python3 packaging/release.py notes 1.0.3 APP  print the notes for it, for the built APP

VERSION holds the first two numbers. The third goes up by one with each release.
Nothing is printed by "version" if the current commit has already been released.
"""
import os
import plistlib
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAILER = re.compile(r"^(co-authored-by|signed-off-by):|generated with \[claude code\]", re.I)


def git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), check=True,
                          stdout=subprocess.PIPE, encoding="utf-8").stdout


def releases(root, *args):
    """Released versions as tuples of numbers, oldest first."""
    found = [re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", t)
             for t in git(root, "tag", "--list", *args).split()]
    return sorted(tuple(int(n) for n in m.groups()) for m in found if m)


def next_version(root):
    if releases(root, "--points-at", "HEAD"):
        return ""
    with open(os.path.join(root, "VERSION")) as f:
        text = f.read().strip()
    if not re.fullmatch(r"\d+\.\d+", text):
        sys.exit("VERSION should hold two numbers, such as 1.0. It holds: %s" % text)
    series = tuple(int(n) for n in text.split("."))
    done = releases(root)
    if done and series < done[-1][:2]:
        sys.exit("VERSION is %s, but %d.%d.%d has already been released." % ((text,) + done[-1]))
    last = [v[2] for v in done if v[:2] == series]
    return "%d.%d.%d" % (series + (last[-1] + 1 if last else 0,))


def changes(root):
    """Each commit since the last release: its title as a heading, then its details."""
    past = releases(root, "--merged", "HEAD")
    span = ["v%d.%d.%d..HEAD" % past[-1]] if past else ["HEAD"]
    out = []
    for entry in git(root, "log", "--no-merges", "--format=%s%n%b%x00", *span).split("\0"):
        lines = [x.rstrip() for x in entry.strip().splitlines() if not TRAILER.search(x)]
        if lines:
            out.append(("### %s\n\n%s" % (lines[0], "\n".join(lines[1:]).strip())).strip())
    return "\n\n".join(out) or "No code changes since the last release."


def notes(root, version, oldest_macos, notarised):
    text = "## What's new\n\n%s\n\n## Install\n\n" % changes(root)
    text += ("Download `Haul-%s-arm64.dmg` below, open it and drag Haul to Applications. "
             "If you're updating, quit Haul first. Your downloads and settings are kept.\n\n"
             "Works on Macs with Apple silicon (M1 or later) and macOS %s or later.\n"
             % (version, oldest_macos))
    if not notarised:
        text += ("\nApple hasn't checked this app, so macOS blocks it the first time. Try to open "
                 "it once, then go to System Settings, Privacy & Security, and click Open Anyway.\n")
    return text


if __name__ == "__main__":
    if sys.argv[1:] == ["version"]:
        print(next_version(ROOT))
    elif len(sys.argv) == 4 and sys.argv[1] == "notes":
        with open(os.path.join(sys.argv[3], "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        print(notes(ROOT, sys.argv[2], info["LSMinimumSystemVersion"],
                    bool(os.environ.get("HAUL_NOTARY_PROFILE"))))
    else:
        sys.exit(__doc__)
