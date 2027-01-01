---
name: test-haul
description: Test Download Manager after changing the engine, server, extension or interface, or when a download bug is reported.
---

# Test Download Manager

1. Run `./dev.sh test`. All tests must pass.
2. For a bug, first add a failing test to `tests/test_haul.py`. `SiteHandler` picks its behaviour from words in the path: `slow`, `flaky`, `limited`, `norange`, `chunked`, `empty`, `named`, `page`, `missing`, `away`. Add a word if none of them reproduces it.
3. Finish with `self.finish(id)`. It compares the SHA-256 of the result, so it catches misplaced bytes as well as wrong sizes.
4. If you touched locks, pausing or resuming, run `test_rapid_pause_resume` 20 times.
5. For interface changes, start a separate copy with `./dev.sh` and try the change with a download running.
6. For extension changes, restart Download Manager so it copies the new files, then press reload on `chrome://extensions`. Check a download with Download Manager open and with it closed. With it closed, the browser must finish the file.

`install.sh`, the window, Finder, the Bin and notifications can only be checked on a Mac. Windows behaviour is tested by the Build workflow on each pull request (`OnWindows` in the tests, and `packaging/check_windows.py`), which also keeps pictures of the window. Linux behaviour is tested there too (`OnLinux`, and `packaging/check_linux.py`, which also runs in a container).
