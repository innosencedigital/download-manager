# Free Download Manager for Mac, Windows and Linux

Download Manager is a free app for macOS, Windows and Linux. It splits files into parts to download faster, keeps your place when you pause, quit or lose your connection, and can take over downloads from your browser.

**[Download the latest version](https://github.com/innosencedigital/download-manager/releases/latest)** for a Mac with Apple silicon (macOS 11 or later), a 64-bit PC (Windows 10 or 11) or Linux. Then follow the steps for [Mac](#on-a-mac), [Windows](#on-windows) or [Linux](#on-linux).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <img src="docs/screenshot.png" alt="The list of downloads, with progress, speed and time left for each one">
</picture>

- Pause, stop, resume and rename downloads, even while they're running.
- Replace a link that has expired and keep your progress.
- Choose how many files download at once, how many connections each one uses, and which goes first.
- Set a start time or a speed limit.
- See and control each part of a download.
- Send downloads from Chrome, Edge, Brave or Arc.
- Close the window and downloads carry on, with an icon in the Mac menu bar or beside the clock on Windows and most Linux desktops.
- Light and dark mode.

## Install

### On a Mac

1. Download the DMG from the [latest release](https://github.com/innosencedigital/download-manager/releases/latest). It needs a Mac with Apple silicon (M1 or later) and macOS 11 or later.
2. Open it and drag Download Manager to Applications.
3. Open Download Manager. macOS blocks it the first time, because Apple hasn't checked it. Go to System Settings, Privacy & Security, and click **Open Anyway**.

To update, quit Download Manager and do the same with the new DMG. Your downloads and settings are kept. If you use the browser extension, open Download Manager once, then press reload on the extension in `chrome://extensions`.

Download Manager used to be called Haul. If you still have `Haul.app`, quit it and delete it: Download Manager uses the same settings, history and unfinished downloads.

### On Windows

Download one of these from the [latest release](https://github.com/innosencedigital/download-manager/releases/latest). Both need 64-bit Windows 10 or 11, and neither needs an administrator.

| File | What it does | To update |
| --- | --- | --- |
| `Download-Manager-…-setup.exe` | Installs the app and adds it to the Start menu. It suits most people. | Run the new one. It closes Download Manager for you. |
| `Download-Manager-…-portable.exe` | Is the app itself, with nothing to install. Keep it anywhere, such as your Documents folder. It takes a few seconds longer to open. | Quit Download Manager, delete the old file and open the new one. |

1. If your browser says the file isn't commonly downloaded, choose to keep it.
2. Open the file. Windows shows **Windows protected your PC** the first time, because it isn't signed. Click **More info**, then **Run anyway**.

If Smart App Control is turned on in Windows 11, it blocks apps that aren't signed and has no **Run anyway** button, so Download Manager won't open.

Both share the same downloads and settings, and updating keeps them. If you use the browser extension, open the new version once, then press reload on the extension in `chrome://extensions`.

### On Linux

Download one of these from the [latest release](https://github.com/innosencedigital/download-manager/releases/latest):

| File | Who it's for | To open it |
| --- | --- | --- |
| `Download-Manager-….deb` | Ubuntu 22.04, Debian 12, Linux Mint 21 and later, on any processor. | Open the file with your software app, or use the command below. Then open Download Manager from your apps. |
| `Download-Manager-…-x86_64.AppImage` | Other systems from 2022 or later, with a 64-bit Intel or AMD processor. It is much larger, because it holds everything it needs. | In the file's properties, allow it to run as a program. Then open it. There is nothing to install. |

To install the `.deb` with a command, open a terminal in the folder it is in:

```bash
sudo apt install ./Download-Manager-*.deb
```

If the AppImage doesn't open, your system may be missing FUSE. Install `fuse3`, or run the file in a terminal with `--appimage-extract-and-run` after its name.

To update, quit Download Manager, then install the new `.deb` or replace the AppImage. Your downloads and settings are kept. If you use the browser extension, open the new version once, then press reload on the extension in `chrome://extensions`.

## Use it

The pictures show the Mac app. The Windows and Linux apps look the same, apart from the title bar and lettering.

Paste one or more links at the top and press **Download**. **Options** sets a start time, priority, folder and number of connections for them.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.gif">
  <img src="docs/demo.gif" alt="Two links are pasted and start downloading. One is opened to show its eight parts, paused, resumed and finished.">
</picture>

| Button | What it does |
| --- | --- |
| Pause | Keeps your progress. **Resume all** starts it again. |
| Stop | Keeps your progress, but **Resume all** leaves it alone. |
| Resume | Carries on from where it left off. |
| Delete | Unfinished: removes it and its partial file. Finished: removes the entry, and moves the file to the Bin (Recycle Bin on Windows, Trash on Linux) only if you choose that. |
| Rename | Changes the name, even while downloading. The ending, such as `.zip`, is added if you leave it off. The file in your folder is renamed straight away. Until the download finishes, its name also ends in `.haulpart`. |
| Replace link | Carries on from a new link to the same file, for when the old one has expired. A failed or running download continues straight away. A paused one waits for **Resume**. |
| Open | Opens the finished file. |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/parts-dark.png">
  <img src="docs/parts.png" alt="A download with its eight parts shown, each with its own progress and speed">
</picture>

**Show parts** opens a view of each connection: how much of its part has arrived, its speed and any problem. If a part fails, the others carry on and Download Manager tries it again when a connection is free. **Retry** tries it straight away.

You can also control each part:

- **Pause this part** holds that part, and its connection waits with it. The other parts carry on. The download waits, marked as paused, if only paused parts are left. **Resume** on the download resumes all of them.
- **Download this part first** sends free connections to that part before any other, including the connections of paused parts. This splits the part in two so that both halves download at once.

**Time elapsed** counts only the time spent downloading, so pauses and waiting are left out. History shows the total for each finished file.

The **connections** menu on each download changes how many it uses, from 1 to 16, even while it is running. More connections help when the server limits the speed of each one. They don't help when your own internet connection is the limit, and some servers refuse extra ones. If you lower the number, the parts already started stay as they are, because each one holds downloaded data. The extra ones are folded into one line and start as others finish.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/settings-dark.png">
  <img src="docs/settings.png" alt="The Settings page, with cards for downloads, this Mac, the browser extension and the version">
</picture>

**Parallel downloads** in the top right sets how many files download at once (1 to 10). To share a speed limit between all downloads, turn on **Settings, Limit download speed**.

Closing the window doesn't quit Download Manager, and downloads carry on. Some Linux desktops are different, as explained below.

**On a Mac,** its icon stays in the menu bar at the top of the screen. While something is downloading, the total speed is shown beside it. The Dock icon has a progress bar while files are downloading, and a count of the downloads that have finished since you last used the window. Files of unknown size don't move the bar. Click the menu bar icon to see how much has arrived and how far along each one is, or to open the window again. To quit, choose **Quit Download Manager** there, or press Command-Q in the window.

**On Windows,** its icon stays in the notification area beside the clock. It may be behind the arrow there. Click the icon to open the window again. Right-click it to see your downloads or to choose **Quit Download Manager**. You can also open the window by opening the app again.

**On Linux,** its icon stays beside the clock. Click it to open the window, see your downloads or choose **Quit Download Manager**. Some desktops, such as GNOME without its AppIndicator extension, don't show these icons. There, closing the window quits Download Manager, and your downloads carry on from the same place when you open it again.

The sun or moon button in the top right switches between light and dark. **Settings, Appearance** can also follow your system.

Your computer stays awake while something is downloading. To change that, turn off **Settings, Keep Mac awake while downloading** (**Keep PC awake** on Windows, **Keep computer awake** on Linux).

## Browser extension

Works in Chrome, Edge, Brave and Arc. Open Download Manager once, then follow the steps in **Settings**. Load the extension from the folder Download Manager shows you, not from this repository: Download Manager's copy has the private token it needs to connect.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/extension-dark.png">
  <img src="docs/extension.png" alt="The extension's pop-up, showing that it is connected and what is downloading" width="330">
</picture>

Click the extension's icon to see your downloads or change how it works:

- **Catch new downloads** sends your browser's downloads to Download Manager. Turn it off to leave them to the browser.
- **Smallest file to catch** leaves smaller files to the browser. It starts at 1 MB.

To send a single link, image, video or audio file, right-click it and choose **Send to Download Manager**.

If Download Manager is closed, or can't fetch the same file, the browser carries on with the download itself. The extension sends Download Manager the site's cookies so that downloads behind a sign-in work. They go only to the app on your computer, and are erased from its database when the download finishes or is deleted.

## Permissions

The Mac app:

| Permission | Why |
| --- | --- |
| Downloads folder | To save your files. macOS also asks if you choose another protected place, such as Desktop, Documents or an external drive. |
| Notifications | To tell you when a download finishes. macOS lists these under Script Editor, not Download Manager. Optional. |
| Local network | Only if you download from another device on your own network. Newer versions of macOS ask the first time. |

It doesn't need your administrator password, camera, microphone, contacts, location, screen recording, accessibility or full disk access. Keeping your Mac awake needs no permission.

The Windows and Linux apps don't ask for any permissions.

The browser extension:

| Permission | Why |
| --- | --- |
| Downloads | To pass new downloads to the app and cancel the browser's copy. |
| Cookies, on all sites | So that downloads behind a sign-in work. They go only to the app on your computer. |
| Right-click menu | To add **Send to Download Manager**. |
| Storage | To remember the extension's own settings. |

Because it covers all sites, the browser warns that the extension can read and change your data on every website. It doesn't read or change any pages, and it doesn't run in private windows.

## Check your version

The window's title shows the version you have. **Settings, About** also shows when it was released. The extension's pop-up shows the same at the bottom. If the app is newer than the extension, the pop-up asks you to press reload in `chrome://extensions`.

## Limits

- Download Manager has to be open for downloads and scheduled starts to run. You can close its window, but if you quit, downloads wait until you open it again.
- Some servers can't resume. Download Manager says so on the download, and pausing one of those starts it again from zero.
- **Replace link** checks that the new link leads to the same version of the file. If it doesn't, nothing changes and your progress is kept. If the server can't resume, it asks before starting again from zero.
- Some sites, such as Google Drive, send a sign-in page when a link expires. Download Manager keeps your progress and asks for a new link. Start the download in your browser again, copy the link of the download itself and use **Replace link**.
- It downloads ordinary web files. It doesn't do torrents or save streaming video.

## Your data

Settings and history are in a folder with the app's old name. To uninstall, quit Download Manager, delete that folder and the app, then remove the extension from your browser.

| | Settings and history | App |
| --- | --- | --- |
| Mac | `~/Library/Application Support/Haul` | In your Applications folder |
| Windows | `%LOCALAPPDATA%\Haul` | In Settings, Apps if you installed it, or the portable `.exe` wherever you put it |
| Linux | `~/.haul` | Run `sudo apt remove download-manager`, or delete the AppImage wherever you put it |

## Work on the code

### Run it from the source code

```bash
./dev.sh          # open Download Manager from the source code
./dev.sh test     # run the automated tests
```

The first run creates a Python environment in `.venv`. This copy keeps its own settings and history in `.dev-data`, so it doesn't affect an installed Download Manager. If you want to test the browser extension with it, load the one from this copy's Settings.

On Linux, `./dev.sh` opens it in your browser. To see its own window, run `.venv/bin/pip install PySide6 QtPy` once.

On Windows, use these in PowerShell instead. The first two are only needed once:

```powershell
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:HAUL_DATA = "$PWD\.dev-data"; $env:HAUL_PORT = 47616; .venv\Scripts\python -m haul
.venv\Scripts\python -m unittest discover tests -v
```

### Build and install it on a Mac

You need Python 3.9 or later to build it. The one from [python.org](https://www.python.org/downloads/macos/) works best.

```bash
./install.sh
```

This builds `Download Manager.app`, puts it in the Applications folder inside your home folder and opens it. macOS will ask to let it use your Downloads folder. To update after changing the code, quit Download Manager and run the script again.

### Build a DMG to share

Send the DMG from a release, or build one yourself:

```bash
./build.sh
```

This makes a DMG in `dist`, such as `Download-Manager-1.1.0-arm64.dmg` (or `x86_64` on an Intel Mac). The app inside is complete, so the other person doesn't need Python. They open the DMG and drag Download Manager to Applications.

- **Which Macs:** a DMG works on the type of Mac that built it, Apple silicon or Intel. The script prints the oldest macOS version it supports.
- **The security warning:** unless the app is notarised by Apple, macOS blocks it the first time. The other person tries to open it once, then goes to System Settings, Privacy & Security, and clicks Open Anyway.
- **Removing the warning:** join the Apple Developer Program (99 USD a year), then set the two values described at the top of `build.sh`. The script signs and notarises the DMG for you.

Nothing of yours goes into the DMG. Each person gets their own settings, history and private token when they first open Download Manager.

### Build the Windows app

This has to run on Windows, with 64-bit Python 3.11 or later:

```powershell
py packaging\build_windows.py
```

This makes the portable app in `dist`, such as `Download-Manager-1.7.0-portable.exe`. If you have [Inno Setup 6](https://jrsoftware.org/isinfo.php), it makes the installer too. Windows shows its warning until the app is signed with a code signing certificate, which costs money each year.

You don't need a Windows PC to get them: GitHub builds every app for each pull request. Open the pull request's **Checks**, choose **Build**, and download `windows`, `mac` or `linux` from the bottom of the page. They are kept for a week.

### Build the Linux apps

This has to run on Linux, with Python 3.9 or later. The `.deb` needs `dpkg-deb`, and the AppImage needs `squashfs-tools`:

```bash
python3 packaging/build_linux.py
```

This makes both files in `dist`. Add `deb` or `appimage` to make only one. The AppImage needs a Linux at least as new as the one that built it. If the build says files are missing, install the packages that have them. [build.yml](.github/workflows/build.yml) lists the ones Ubuntu 22.04 needs.

### Publish a release

Merging a pull request into `main` publishes a release on GitHub if its title says which part of the version number goes up:

| In the title | Use it for | From 1.2.3 to |
| --- | --- | --- |
| `[major]` | A big change to how Download Manager works | 2.0.0 |
| `[minor]` | A new feature | 1.3.0 |
| `[patch]` | A fix or small change | 1.2.4 |

For example: `Rename downloads [minor]`. Without one of these, nothing is published. Pushing straight to `main` doesn't publish anything either.

GitHub runs the tests on macOS, Windows and Linux, builds the DMG for Apple silicon, both Windows files and both Linux files, checks that each one works, and lists what changed. It takes a few minutes. If anything fails on any system, nothing is published.

- **Release notes:** they come from the commit messages since the last release. The first line becomes a heading and the lines below it become the details, so write them for the people who use Download Manager.
- **Forgot the title?** On GitHub, open Actions, Release, choose Run workflow and pick major, minor or patch.
