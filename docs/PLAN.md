# Plan

## Goal

A download manager for personal use on macOS, Windows and Linux: many downloads at once, reliable pause and resume, one list of everything, and hand-off from the browser.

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
- [x] A release on GitHub for each merged pull request marked `[major]`, `[minor]` or `[patch]`: version number, DMG, Windows installer, portable `.exe`, `.deb`, AppImage and notes
- [x] Windows app, with a notification-area icon
- [x] Linux app: a `.deb` and an AppImage, with an icon beside the clock
- [ ] Linux app tried by a person on a real desktop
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
| A `.deb` and an AppImage for Linux | The `.deb` uses the system's Python and GTK browser engine, so it is under 1 MB and suits any processor. The AppImage carries Python and Qt's engine, so it is large but runs on most systems |
| On Linux, closing the window quits if the desktop shows no icons | Plain GNOME has nowhere to put one, so nobody could find the app again |
| Plain HTML and CSS, not React, shadcn/ui or Tailwind | Four screens don't justify a build step and extra packages to keep updated |
| SQLite, saved once a second | A crash costs about a second of progress |
| Extension pauses the browser's copy until Download Manager accepts | A failed hand-off never loses a download |
| Closing the window hides it, Quit ends the app | The menu bar icon needs the app running, and downloads shouldn't stop because a window closed |
| Stop keeps progress, Delete discards it | Only the button named Delete can lose anything |

## Still to check on a real Mac

- The first click on Resume after switching to another app
- `install.sh`

## Still to check on a real Windows PC

GitHub's Windows machine runs the tests, then opens both kinds of app, downloads a file, closes the window and brings it back. It also installs, updates and uninstalls. A person still needs to check:

- The SmartScreen steps in the README, the installer's pages, and whether a virus scanner objects
- The notification-area icon: its menu, Quit, and the messages when the window closes and a download finishes
- **Show in File Explorer**, **Open**, and a file too big for the Recycle Bin, which should ask before deleting
- Light and dark title bars, more than one screen, and a scaled display
- Pasting links with a right-click, and the extension in Chrome and Edge
- Staying awake during a long download, and shutting Windows down during one
- Windows 10

## Still to check on a real Linux desktop

GitHub installs the `.deb` and opens the AppImage on Ubuntu 22.04 and 24.04, downloads a file, closes the window, brings it back, uses the icon's menu and quits. A person still needs to check:

- The icon beside the clock on Ubuntu, KDE Plasma and Cinnamon, and that closing the window quits on plain GNOME
- **Show in folder**, **Open** and **Move file to Trash** in each desktop's file manager
- Light, dark and **Same as system**, a scaled display, and Wayland
- Staying awake during a long download, on GNOME and KDE Plasma
- The message when a download finishes, and the extension in Chrome

## Ideas for later

- An AppImage for ARM (the `.deb` already works there)
- Progress on the Windows taskbar button, like the Dock icon's
- Sign the Windows app, so it opens without a warning
- Build an Intel DMG in each release too
- Change the start time of a download already in the list
- Check a file against a published checksum
- Safari extension (needs Xcode)
