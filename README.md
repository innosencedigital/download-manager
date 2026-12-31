# Free Download Manager for Mac

Download Manager is a free app for macOS. It splits files into parts to download faster, keeps your place when you pause, quit or lose your connection, and can take over downloads from Chrome.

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
- Light and dark mode.

## Install

1. Download the DMG from the [latest release](https://github.com/innosencedigital/download-manager/releases/latest). It needs a Mac with Apple silicon (M1 or later) and macOS 11 or later.
2. Open it and drag Download Manager to Applications.
3. Open Download Manager. macOS blocks it the first time, because Apple hasn't checked it. Go to System Settings, Privacy & Security, and click **Open Anyway**.

To update, quit Download Manager and do the same with the new DMG. Your downloads and settings are kept. If you use the browser extension, open Download Manager once, then press reload on the extension in `chrome://extensions`.

Download Manager used to be called Haul. If you still have `Haul.app`, quit it and delete it: Download Manager uses the same settings, history and unfinished downloads.

## Use it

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
| Delete | Unfinished: removes it and its partial file. Finished: removes the entry, and moves the file to the Bin only if you choose that. |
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

Closing the window doesn't quit Download Manager. Downloads carry on, and its icon stays in the menu bar at the top of the screen. While something is downloading, the total speed is shown beside it. The Dock icon has a progress bar while files are downloading, and a count of the downloads that have finished since you last used the window. Files of unknown size don't move the bar. Click the menu bar icon to see how much has arrived and how far along each one is, or to open the window again. To quit, choose **Quit Download Manager** there, or press Command-Q in the window.

The sun or moon button in the top right switches between light and dark. **Settings, Appearance** can also follow macOS.

Your Mac stays awake while something is downloading. To change that, turn off **Settings, Keep Mac awake while downloading**.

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

If Download Manager is closed, or can't fetch the same file, the browser carries on with the download itself. The extension sends Download Manager the site's cookies so that downloads behind a sign-in work. They go only to the app on your Mac, and are erased from its database when the download finishes or is deleted.

## Permissions

The Mac app:

| Permission | Why |
| --- | --- |
| Downloads folder | To save your files. macOS also asks if you choose another protected place, such as Desktop, Documents or an external drive. |
| Notifications | To tell you when a download finishes. macOS lists these under Script Editor, not Download Manager. Optional. |
| Local network | Only if you download from another device on your own network. Newer versions of macOS ask the first time. |

It doesn't need your administrator password, camera, microphone, contacts, location, screen recording, accessibility or full disk access. Keeping your Mac awake needs no permission.

The browser extension:

| Permission | Why |
| --- | --- |
| Downloads | To pass new downloads to the app and cancel the browser's copy. |
| Cookies, on all sites | So that downloads behind a sign-in work. They go only to the app on your Mac. |
| Right-click menu | To add **Send to Download Manager**. |
| Storage | To remember the extension's own settings. |

Because it covers all sites, the browser warns that the extension can read and change your data on every website. It doesn't read or change any pages, and it doesn't run in private windows.

## Check your version

The window's title shows the version you have. **Settings, About** also shows when it was released. The extension's pop-up shows the same at the bottom. If the app is newer than the extension, the pop-up asks you to press reload in `chrome://extensions`.

## Limits

- Download Manager has to be open for downloads and scheduled starts to run. You can close its window, but if you quit, downloads wait until you open it again.
- Some servers can't resume. Download Manager says so on the download, and pausing one of those starts it again from zero.
- **Replace link** checks that the new link leads to the same version of the file. If it doesn't, nothing changes and your progress is kept. If the server can't resume, the file starts again from zero.
- It downloads ordinary web files. It doesn't do torrents or save streaming video.

## Your data

Settings and history are in `~/Library/Application Support/Haul`, the app's old name. To uninstall, delete that folder and Download Manager from your Applications folder, then remove the extension from your browser.

## Work on the code

### Run it from the source code

```bash
./dev.sh          # open Download Manager from the source code
./dev.sh test     # run the automated tests
```

The first run creates a Python environment in `.venv`. This copy keeps its own settings and history in `.dev-data`, so it doesn't affect an installed Download Manager. If you want to test the browser extension with it, load the one from this copy's Settings.

### Build and install it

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

### Publish a release

Merging a pull request into `main` publishes a release on GitHub if its title says which part of the version number goes up:

| In the title | Use it for | From 1.2.3 to |
| --- | --- | --- |
| `[major]` | A big change to how Download Manager works | 2.0.0 |
| `[minor]` | A new feature | 1.3.0 |
| `[patch]` | A fix or small change | 1.2.4 |

For example: `Rename downloads [minor]`. Without one of these, nothing is published. Pushing straight to `main` doesn't publish anything either.

GitHub runs the tests, builds the DMG for Apple silicon and lists what changed. It takes a few minutes. If a test fails, nothing is published.

- **Release notes:** they come from the commit messages since the last release. The first line becomes a heading and the lines below it become the details, so write them for the people who use Download Manager.
- **Forgot the title?** On GitHub, open Actions, Release, choose Run workflow and pick major, minor or patch.
