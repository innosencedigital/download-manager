# Haul

A download manager for macOS. It splits files into parts to download faster, keeps your place when you pause, quit or lose your connection, and can take over downloads from Chrome.

![Haul's list of downloads](docs/screenshot.png)

## Try it first

```bash
./dev.sh          # open Haul from the source code
./dev.sh test     # run the automated tests
```

The first run creates a Python environment in `.venv`. This copy keeps its own settings and history in `.dev-data`, so it doesn't affect an installed Haul. If you want to test the browser extension with it, load the one from this copy's Settings.

## Install it for yourself

You need Python 3.9 or later to build it. The one from [python.org](https://www.python.org/downloads/macos/) works best.

```bash
./install.sh
```

This builds `Haul.app`, puts it in the Applications folder inside your home folder and opens it. macOS will ask to let it use your Downloads folder. To update after changing the code, quit Haul and run the script again.

## Releases

Merging a pull request into `main` publishes a release on GitHub if its title says which part of the version number goes up:

| In the title | Use it for | From 1.2.3 to |
| --- | --- | --- |
| `[major]` | A big change to how Haul works | 2.0.0 |
| `[minor]` | A new feature | 1.3.0 |
| `[patch]` | A fix or small change | 1.2.4 |

For example: `Rename downloads [minor]`. Without one of these, nothing is published. Pushing straight to `main` doesn't publish anything either.

GitHub runs the tests, builds the DMG for Apple silicon and lists what changed. It takes a few minutes. If a test fails, nothing is published.

- **Release notes:** they come from the commit messages since the last release. The first line becomes a heading and the lines below it become the details, so write them for the people who use Haul.
- **Forgot the title?** On GitHub, open Actions, Release, choose Run workflow and pick major, minor or patch.

## Share it

Send the DMG from a release, or build one yourself:

```bash
./build.sh
```

This makes a DMG in `dist`, such as `Haul-1.0.0-arm64.dmg` (or `x86_64` on an Intel Mac). The app inside is complete, so the other person doesn't need Python. They open the DMG and drag Haul to Applications.

- **Which Macs:** a DMG works on the type of Mac that built it, Apple silicon or Intel. The script prints the oldest macOS version it supports.
- **The security warning:** unless the app is notarised by Apple, macOS blocks it the first time. The other person tries to open it once, then goes to System Settings, Privacy & Security, and clicks Open Anyway.
- **Removing the warning:** join the Apple Developer Program (99 USD a year), then set the two values described at the top of `build.sh`. The script signs and notarises the DMG for you.

Nothing of yours goes into the DMG. Each person gets their own settings, history and private token when they first open Haul.

## Buttons

| Button | What it does |
| --- | --- |
| Pause | Keeps your progress. **Resume all** starts it again. |
| Stop | Keeps your progress, but **Resume all** leaves it alone. |
| Resume | Carries on from where it left off. |
| Delete | Unfinished: removes it and its partial file. Finished: removes the entry, and moves the file to the Bin only if you choose that. |
| Rename | Changes the name, even while downloading. The extension is added if you leave it off. If the download has finished, the file itself is renamed. |
| Open | Opens the finished file. |

**Show parts** opens a view of each connection: how much of its part has arrived, its speed and any problem. If a part fails, the others carry on and Haul tries it again when a connection is free. **Retry** tries it straight away.

You can also control each part:

- **Pause this part** holds that part, and its connection waits with it. The other parts carry on. The download waits, marked as paused, if only paused parts are left. **Resume** on the download resumes all of them.
- **Download this part first** sends free connections to that part before any other, including the connections of paused parts. This splits the part in two so that both halves download at once.

**Time elapsed** counts only the time spent downloading, so pauses and waiting are left out. History shows the total for each finished file.

The **connections** menu on each download changes how many it uses, from 1 to 16, even while it is running. More connections help when the server limits the speed of each one. They don't help when your own internet connection is the limit, and some servers refuse extra ones. If you lower the number, the parts already started stay as they are, because each one holds downloaded data. The extra ones are folded into one line and start as others finish.

**Parallel downloads** in the top right sets how many files download at once (1 to 10). **Options** sets a start time, priority, folder and number of connections for new downloads.

The sun or moon button in the top right switches between light and dark. **Settings, Appearance** can also follow macOS.

## Browser extension

Works in Chrome, Edge, Brave and Arc. Open Haul once, then follow the steps in **Settings**. Load the extension from the folder Haul shows you, not from this repository: Haul's copy has the private token it needs to connect.

If Haul is closed, or can't fetch the same file, the browser carries on with the download itself. The extension sends Haul the site's cookies so that downloads behind a sign-in work. They go only to the app on your Mac, and are erased from its database when the download finishes or is deleted.

## Limits

- Haul has to be open for downloads and scheduled starts to run. Closing the window quits it, and it carries on when you open it again.
- Some servers can't resume. Haul says so on the download, and pausing one of those starts it again from zero.
- It downloads ordinary web files. It doesn't do torrents or save streaming video.

## Your data

Settings and history are in `~/Library/Application Support/Haul`. To uninstall, delete that folder and `~/Applications/Haul.app`.
