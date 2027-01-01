# Download Manager

Download manager for macOS, Windows and Linux. Python standard library engine, local web UI in a pywebview window, Chrome extension. See `docs/PLAN.md` for status and decisions.

The app used to be called Haul. Use Download Manager in anything people see. Keep `haul` where it is internal: the `haul` package, `HAUL_` variables, the `X-Haul-Token` header, the `.haulpart` ending, the bundle id `local.haul.app` and the data folders `~/Library/Application Support/Haul`, `%LOCALAPPDATA%\Haul` and `~/.haul`. Changing those would lose people's downloads or break their extension.

## Commands

- Set up `.venv` and run from source: `./dev.sh` (data in `.dev-data`, port 47616)
- Test: `./dev.sh test` (under a minute, no network needed)
- Install it on this Mac: `./install.sh`
- Build a DMG to share: `./build.sh` (output in `dist/`, Mac only)
- Build the installer and portable `.exe`: `py packaging\build_windows.py` (Windows only; GitHub also builds it for each pull request)
- Build the `.deb` and AppImage: `python3 packaging/build_linux.py` (Linux only; GitHub also builds them)

## Getting changes into `main`

- Never push to `main`. Work on a branch and raise a pull request for the owner to merge.
- Put `[major]`, `[minor]` or `[patch]` in the pull request's title only if merging it should publish a release.

## Layout

- `haul/engine.py`: queue, transfers, SQLite storage. No UI code here.
- `haul/server.py`: API on 127.0.0.1, plus the macOS open and reveal calls.
- `haul/__main__.py`: start-up, window, token, writes the extension's `config.js`.
- `haul/menubar.py`: the menu bar icon and its progress menu (worded like the extension's pop-up), the Dock icon's progress bar and finished count, closing the window without quitting, and saving when macOS ends the app.
- `haul/windows.py`: what Windows does differently (files, Recycle Bin, dialogs), through `ctypes`. Imported only on Windows.
- `haul/tray.py`: the Windows counterpart of `menubar.py`: the notification-area icon, messages, title bar colour and closing without quitting.
- `haul/linux.py`: what Linux does differently, through common desktop tools. Start other programs with its `run` or `start`, or they get the AppImage's libraries.
- `haul/linux_tray.py`: the Linux counterpart of `menubar.py`, with one class for GTK (the `.deb`) and one for Qt (the AppImage).
- `haul/__init__.py`: `ABOUT`, the version and time shown in Settings and the extension. `build.sh`, `build_windows.py` and `build_linux.py` write them to `build.json`; only the release workflow sets `HAUL_RELEASED`, so other builds don't claim to be releases.
- `haul/web/`: the interface. `theme.js` picks light or dark before the page is drawn. Plain HTML, CSS and JS with no build step. Wording is written for a Mac; `WINDOWS_WORDS` and `LINUX_WORDS` in `server.py` swap it, in the extension too.
- `extension/`: Manifest V3 extension. Its pop-up repeats the colours from `haul/web/style.css`, so change both.
- `.claude/skills/`: how to test Download Manager and how to change its interface.
- `packaging/`: PyInstaller recipe, entry point, entitlements and the icon. To change the icon, edit `icon.svg` and run `.venv/bin/python packaging/make_icons.py`. New files the app needs at run time must be added to `datas` in `Haul.spec`. `installer.iss` is the Windows installer. `check_windows.py` and `check_linux.py` try the built apps on GitHub.
- `.github/workflows/build.yml`: tests and builds every app for each pull request, without publishing.
- `.github/workflows/release.yml`: when a pull request into `main` is merged with `[major]`, `[minor]` or `[patch]` in its title, runs `build.yml` and publishes a release if every job passed. Direct pushes publish nothing. `packaging/release.py` picks the version from the newest `v` tag and writes the notes from commit messages, so write those for people who use Download Manager: a short title, then `- ` details.
- `tests/test_haul.py`: includes a test server that drops, limits and changes files.

## Rules that protect people's files

- After `Runner.halt()` returns, nothing may write to the file. Writes happen under `Runner.lock`, after checking `stop`.
- Lock order is `Engine.lock`, then `Runner.lock`. Never take them the other way round.
- Never give a paused part to a worker. A paused part keeps its connection's place (`_places_taken`), so pausing and resuming doesn't change the number of parts. A download with only paused parts left becomes paused and gives up its slot.
- A runner may change its item only while `engine.runners[id] is self`. Otherwise it has been paused or replaced.
- Resumed requests send `If-Range`, and the reply's offset and size are checked. Never join parts from two versions of a file.
- Never overwrite an existing file. Use `_free_name`.
- Renaming an unfinished download renames its part file too, through `_move_part`, which saves both names first so quitting partway loses nothing. Open or look for a part file only under `Engine.lock`, or a rename could move it in between. `_names_in_use` keeps other downloads off it.
- Deleting a finished download keeps its file unless the person chose the Bin.
- Open part files with `open_part`, and rename or delete files with `move` and `remove`. Windows refuses to rename a file opened any other way, and virus scanners hold new files for a moment.
- Never let Windows delete a file for good in place of the Recycle Bin (`has_bin`, and the warning flag in `recycle`).

## Rules that keep the window reliable

- Change labels with `put()`, never by assigning `textContent` on every refresh. WebKit drops a click if the text under the pointer is replaced while the button is down.
- Part numbers are positions in `Runner.segments`. Only append to that list; never reorder it.
- `accept_first_click` and `stay_responsive` in `__main__.py` handle macOS focus and background slowdown. `menubar.add` replaces pywebview's close handling. Check all three by hand on a Mac after upgrading pywebview.
- On Windows, touch the window and its icon only through `Tray._later`, which uses the window's own thread. Closing hides the window only when the person closed it; blocking the other reasons would stop Windows shutting down.
- On Linux, touch the window and its icon only through `desk.later`. Closing may hide the window only while `desk.visible()`, or there would be no way back to it.

## Rules that protect the computer

- Listen on 127.0.0.1 only. Keep the token check and the Host check on every API call. On Windows, keep the port exclusive (`SO_EXCLUSIVEADDRUSE`) and never set `SO_REUSEADDR`, which would let another program share it.
- Cookies must not follow a redirect to another site.
- Put file names on the page with `textContent`, never `innerHTML`. Pass paths to macOS tools as arguments, never inside a script string.
- Never commit a filled-in `extension/config.js`. It would contain the token.

## Style

- Colours live at the top of `haul/web/style.css`, once for light and once for dark. Each kind of detail keeps one colour everywhere: size blue, speed green, time left amber, time elapsed violet. Each state sets `--tone`: downloading the accent (`--water`: teal in light, blue in dark), paused amber, failed red, finished green, scheduled violet.
- Text and label colours need a contrast of at least 4.5 to 1 in both themes.
- Support Python 3.9: no `match`, no `X | None` annotations.
- The engine and server use the standard library only (`certifi` is optional).
- British spelling and sentence case in the interface. Errors say what happened and what to do.
