"""The icon in the macOS menu bar, which shows progress and stays when the window is closed.

Also the Dock icon's progress bar, and its count of downloads that finished unseen.
"""
import sys
import threading
import time

BARS = ((2, 7), (7, 4), (12, 9))        # left edge and lowest point of each bar in the icon
SHOWN = 3                               # downloads listed in the menu, as in the extension


def size(n):
    """The same wording as size() in app.js."""
    units = ["bytes", "KB", "MB", "GB", "TB"]
    i = 0
    while n >= 1000 and i < 4:
        n /= 1000
        i += 1
    return "%.*f %s" % (1 if i and n < 100 else 0, n, units[i])


def describe(d):
    """One download's line in the menu, worded as in the extension's pop-up."""
    name = d["name"]
    if len(name) > 40:
        name = name[:24] + "\u2026" + name[-15:]        # keep the ending, such as .zip
    if d["status"] == "error":
        return name + "  Failed"
    word = {"paused": "Paused", "stopped": "Stopped", "queued": "Waiting",
            "scheduled": "Scheduled", "retrying": "Reconnecting"}.get(d["status"])
    percent = "%d%%" % (d["done"] * 100 // d["size"]) if d["size"] else None
    return name + "  " + ", ".join(filter(None, [word, percent]))


def summary(state):
    """What to show for engine.state(): the text beside the icon, the menu's lines and how
    far the Dock icon's bar is filled, from 0 to 100, or None for no bar.

    The lines are the speed and count, the amount downloaded, SHOWN downloads and
    how many more there are. An empty line is hidden.
    """
    active = [d for d in state["items"] if d["status"] == "downloading"]
    beside, now, amount = "", "Nothing downloading", ""
    if active:
        beside = size(state["speed"]) + "/s"
        now = "%s, %d downloading" % (beside, len(active))
        amount = size(sum(d["done"] for d in active))
        if all(d["size"] for d in active):
            amount += " of " + size(sum(d["size"] for d in active))
        amount += " downloaded"
    sized = [d for d in active if d["size"]]              # the bar can only count these
    total = sum(d["size"] for d in sized)
    filled = sum(d["done"] for d in sized) * 100 // total if total else 0
    rank = {"downloading": 0, "error": 1}
    names = [describe(d) for d in sorted(state["items"], key=lambda d: rank.get(d["status"], 2))]
    more = len(names) - SHOWN
    names = (names + [""] * SHOWN)[:SHOWN]
    return beside, [now, amount] + names + [
        "%d more in Download Manager" % more if more > 0 else ""], filled if active else None


def draw_icon():
    """The app icon's three bars and baseline. macOS colours it to suit the menu bar."""
    from AppKit import NSColor, NSImage, NSRectFill

    def draw(rect):
        NSColor.blackColor().set()
        for left, bottom in BARS:
            NSRectFill(((left, bottom), (4, 16 - bottom)))
        NSRectFill(((2, 1), (14, 2)))
        return True

    image = NSImage.imageWithSize_flipped_drawingHandler_((18, 18), False, draw)
    image.setTemplate_(True)
    return image


def draw_dock_icon(app_icon, percent):
    """The app icon with a progress bar across the bottom."""
    from AppKit import NSBezierPath, NSColor, NSCompositingOperationSourceOver, NSImage

    def bar(left, bottom, width, height, *colour):
        NSColor.colorWithSRGBRed_green_blue_alpha_(*colour).set()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((left, bottom), (width, height)), height / 2, height / 2).fill()

    def draw(rect):
        app_icon.drawInRect_fromRect_operation_fraction_(
            rect, ((0, 0), (0, 0)), NSCompositingOperationSourceOver, 1)
        bar(12, 14, 104, 18, 1, 1, 1, 1)
        bar(14, 16, 100, 14, .09, .09, .1, 1)
        if percent:
            bar(14, 16, max(14, percent), 14, .35, .66, 1, 1)
        return True

    return NSImage.imageWithSize_flipped_drawingHandler_((128, 128), False, draw)


def add(engine, show):
    """Add the icon and keep the app running when its window is closed.

    Returns the icon, which lasts while it is referenced. If it can't be added,
    returns None and closing the window still quits.
    """
    try:
        import objc
        from AppKit import (NSApplication, NSFont, NSImageLeft, NSImageView, NSMenu, NSMenuItem,
                            NSNotificationCenter, NSObject, NSStatusBar,
                            NSVariableStatusItemLength, NSWindowDidExitFullScreenNotification,
                            NSWindowStyleMaskFullScreen)
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView

        class MenuBarIcon(NSObject):
            def open_(self, sender):
                show()

            def leftFullScreen_(self, notification):
                window = notification.object()
                NSNotificationCenter.defaultCenter().removeObserver_name_object_(
                    self, NSWindowDidExitFullScreenNotification, window)
                window.orderOut_(None)

        icon = MenuBarIcon.alloc().init()
        app = NSApplication.sharedApplication()
        menu = NSMenu.alloc().init()

        def line(text, action="open:", target=icon):
            item = menu.addItemWithTitle_action_keyEquivalent_(text, action, "")
            item.setTarget_(target)
            return item

        line("Open Download Manager")
        menu.addItem_(NSMenuItem.separatorItem())
        lines = [line("") for _ in range(SHOWN + 3)]     # clicking any of them opens the window
        menu.addItem_(NSMenuItem.separatorItem())
        line("Quit Download Manager", "terminate:", app)

        icon.item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        icon.item.setMenu_(menu)
        button = icon.item.button()
        button.setImage_(draw_icon())
        button.setImagePosition_(NSImageLeft)
        button.setFont_(NSFont.monospacedDigitSystemFontOfSize_weight_(12, 0))
        button.setToolTip_("Download Manager")
        button.setAccessibilityLabel_("Download Manager")

        icon.in_front, icon.seen = True, time.time()     # whether, and when, the window was in use
        icon.bar = False                                 # whether the Dock icon has its bar
        dock, app_icon = app.dockTile(), app.applicationIconImage()

        def look():
            icon.in_front = bool(app.isActive() and app.keyWindow())
            if icon.in_front:
                icon.seen = time.time()

        def draw(beside, texts, percent, finished):
            button.setTitle_(beside and " " + beside)
            for item, text in zip(lines, texts):
                item.setTitle_(text)
                item.setHidden_(not text)
            if percent is not None or icon.bar:          # otherwise leave the icon alone
                image = app_icon if percent is None else draw_dock_icon(app_icon, percent)
                plain = percent is None and getattr(sys, "frozen", False)
                # From source, a plain icon would be Python's, so draw ours instead.
                dock.setContentView_(None if plain else NSImageView.imageViewWithImage_(image))
                dock.display()
                icon.bar = percent is not None
            dock.setBadgeLabel_(str(finished) if finished else None)

        def watch():
            # On its own thread, because the engine's lock could hold up the window.
            last = None
            while not engine.closed:
                AppHelper.callAfter(look)
                finished = 0 if icon.in_front else engine.finished_since(icon.seen)
                latest = summary(engine.state()) + (finished,)
                if latest != last:
                    AppHelper.callAfter(draw, *latest)
                    last = latest
                time.sleep(1)

        def windowShouldClose_(self, window):
            if window.styleMask() & NSWindowStyleMaskFullScreen:
                # Hiding a full-screen window leaves an empty black screen, so leave that first.
                NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
                    icon, "leftFullScreen:", NSWindowDidExitFullScreenNotification, window)
                window.toggleFullScreen_(None)
            else:
                window.orderOut_(None)
            return False

        def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
            show()                               # the Dock icon was clicked
            return False

        def applicationWillTerminate_(self, notification):
            engine.close()                       # macOS ends the app without returning to main()

        yes_no = objc._C_NSBOOL
        objc.classAddMethods(BrowserView.AppDelegate, [
            objc.selector(applicationShouldHandleReopen_hasVisibleWindows_,
                          signature=yes_no + b"@:@" + yes_no),
            objc.selector(applicationWillTerminate_, signature=b"v@:@")])
        # Last, so that closing still quits if there is no icon to come back from.
        objc.classAddMethods(BrowserView.WindowDelegate, [
            objc.selector(windowShouldClose_, signature=yes_no + b"@:@")])
        draw(*summary(engine.state()), 0)
        threading.Thread(target=watch, daemon=True).start()
        return icon
    except Exception as e:
        print("menu bar:", e, file=sys.stderr)
