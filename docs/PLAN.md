# Plan

## Goal

A download manager for personal use on macOS and Windows: many downloads at once, reliable pause and resume, one list of everything, and hand-off from the browser.

## Version 1

- [x] Multi-part downloads, 1 to 16 connections each
- [x] Several downloads at once, with a limit of 1 to 10
- [x] Pause, stop, resume, restart
- [x] Resume after quitting, a crash or a lost connection
- [x] Queue with priorities, scheduled start and a shared speed limit
- [x] Part-by-part view with speed, retry, pause, resume and "first"
- [x] Change the number of connections while a download is running
- [x] Rename a download, before, during or after
- [x] Replace an expired link without losing progress
- [x] Light, dark or same as macOS
- [x] Menu bar icon that shows progress, opens the window, and keeps downloads going when it is closed
- [x] Progress bar on the Dock icon, and a count of finished downloads
- [x] List of all downloads, with search, open and delete
- [x] History that survives restarts
- [x] Browser extension that falls back to the browser
- [x] Automated tests
- [x] Self-contained app and DMG build script
- [x] A release on GitHub for each merged pull request marked `[major]`, `[minor]` or `[patch]`: version number, DMG, Windows installer, portable `.exe` and notes
- [x] Windows app, with a notification-area icon
- [ ] Windows app tried by a person on a real PC
- [x] First run of `build.sh` and the app window on a real Mac
- [ ] First run of `install.sh`
- [ ] Extension checked in everyday Chrome on the Mac

## Decisions

| Decision | Reason |
| --- | --- |
| Python with a web UI, not Swift | Easy to change, needs no Xcode, and the engine can be tested on any system |
| Threads, not asyncio | At most 160 connections, and the standard library is enough |
| Split the largest remaining part when a connection is free | One slow connection doesn't hold up the end of a file |
| PyInstaller for the app and DMG | People you share it with don't need Python |
| An installer and a portable `.exe` for Windows | The installer opens faster and adds a Start menu entry. The portable one needs no installing. Neither needs an administrator |
| Plain HTML and CSS, not React, shadcn/ui or Tailwind | Four screens don't justify a build step and extra packages to keep updated |
| SQLite, saved once a second | A crash costs about a second of progress |
| Extension pauses the browser's copy until Download Manager accepts | A failed hand-off never loses a download |
| Closing the window hides it, Quit ends the app | The menu bar icon needs the app running, and downloads shouldn't stop because a window closed |
| Stop keeps progress, Delete discards it | Only the button named Delete can lose anything |

## Still to check on a real Mac

- The first click on Resume after switching to another app
- `install.sh`
- `tools/ps5_speed_test.py` against the PS5

## Still to check on a real Windows PC

GitHub's Windows machine runs the tests, then opens both kinds of app, downloads a file, closes the window and brings it back. It also installs, updates and uninstalls. A person still needs to check:

- The SmartScreen steps in the README, the installer's pages, and whether a virus scanner objects
- The notification-area icon: its menu, Quit, and the messages when the window closes and a download finishes
- **Show in File Explorer**, **Open**, and a file too big for the Recycle Bin, which should ask before deleting
- Light and dark title bars, more than one screen, and a scaled display
- Pasting links with a right-click, and the extension in Chrome and Edge
- Staying awake during a long download, and shutting Windows down during one
- Windows 10

## Ideas for later

- Progress on the Windows taskbar button, like the Dock icon's
- Sign the Windows app, so it opens without a warning

- Send files to a PS5 over FTP: see `PS5-UPLOAD-PLAN.md`
- Build an Intel DMG in each release too
- Change the start time of a download already in the list
- Check a file against a published checksum
- Safari extension (needs Xcode)
