"""The icon beside the clock on Linux, which stays when the window is closed.

It does the job menubar.py does on a Mac, with the same wording. The .deb draws its window with
GTK and the AppImage with Qt, so there is one small class for each. Some desktops, such as plain
GNOME, show no icons. Closing the window quits there, as nothing would be left to click.
"""
import os
import signal
import sys
import threading
import time

from . import linux
from .menubar import SHOWN, summary

APP_ID = "download-manager"                 # matches the .desktop file, which has the app's icon
STILL_OPEN = ("Downloads carry on while the window is closed. To open it again or quit, "
              "click its icon beside the clock.")


def toolkit():
    """Which of the two to use. Also tells the desktop which app the window belongs to."""
    if os.environ.get("PYWEBVIEW_GUI") != "qt":
        try:
            from gi.repository import GLib
            GLib.set_prgname(APP_ID)
            GLib.set_application_name("Download Manager")
            return "gtk"
        except ImportError:
            pass
    if not linux.sandbox_works():
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")   # the desktop's own dialogs
    try:
        from qtpy.QtGui import QGuiApplication
        QGuiApplication.setApplicationName(APP_ID)
        QGuiApplication.setDesktopFileName(APP_ID)
    except ImportError as e:                # Qt is missing, or a system library it needs
        print("window:", e, file=sys.stderr)
        return None                         # main() opens a browser instead
    return "qt"


class Gtk:
    def __init__(self, tray, icon_path):
        from gi.repository import GLib, Gtk as gtk
        self.glib, self.gtk, self.window = GLib, gtk, tray.window.native
        self.indicator = None
        # Python's own handler waits until something happens in the window.
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, tray.quit)
        import gi
        try:
            gi.require_version("AyatanaAppIndicator3", "0.1")
        except ValueError:
            return
        from gi.repository import AyatanaAppIndicator3 as ind
        menu = gtk.Menu()

        def line(text, action):
            item = gtk.MenuItem(label=text)
            item.connect("activate", lambda item: action())
            menu.append(item)
            return item

        line("Open Download Manager", tray.show)
        menu.append(gtk.SeparatorMenuItem())
        self.lines = [line("", tray.show) for _ in range(SHOWN + 3)]
        menu.append(gtk.SeparatorMenuItem())
        line("Quit Download Manager", tray.quit)
        menu.show_all()
        self.indicator = ind.Indicator.new(APP_ID, icon_path,
                                           ind.IndicatorCategory.APPLICATION_STATUS)
        self.indicator.set_title("Download Manager")
        self.indicator.set_status(ind.IndicatorStatus.ACTIVE)
        self.indicator.set_menu(menu)

    def later(self, action, *args):
        def run():
            action(*args)
            return False                    # or GTK would run it again
        self.glib.idle_add(run)

    def visible(self):
        return bool(self.indicator and self.indicator.get_property("connected"))

    def draw(self, beside, texts, percent):
        if self.indicator:
            self.indicator.set_label(beside, "")
            for item, text in zip(self.lines, texts):
                item.set_label(text)
                item.set_visible(bool(text))

    def show(self):
        self.window.show_all()
        self.window.deiconify()
        self.window.present()

    def theme(self, choice):
        settings = self.gtk.Settings.get_default()
        name = "gtk-application-prefer-dark-theme"
        if choice == "system":
            settings.reset_property(name)
        else:
            settings.set_property(name, choice == "dark")


class Qt:
    def __init__(self, tray, icon_path):
        from qtpy.QtCore import QObject, Qt as qt, Signal
        from qtpy.QtGui import QGuiApplication, QIcon
        from qtpy.QtWidgets import QMenu, QSystemTrayIcon

        class Later(QObject):
            run = Signal(object)

        self.qt, self.app, self.window = qt, QGuiApplication, tray.window.native
        self.runner = Later()
        self.runner.run.connect(lambda action: action(), qt.QueuedConnection)
        signal.signal(signal.SIGTERM, lambda *a: tray.quit())   # pywebview wakes Python for these
        self.window.setWindowIcon(QIcon(icon_path))
        self.menu = QMenu()
        self.menu.addAction("Open Download Manager", tray.show)
        self.menu.addSeparator()
        self.lines = [self.menu.addAction("", tray.show) for _ in range(SHOWN + 3)]
        self.menu.addSeparator()
        self.menu.addAction("Quit Download Manager", tray.quit)
        self.icon = QSystemTrayIcon(QIcon(icon_path))
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(
            lambda why: why == QSystemTrayIcon.ActivationReason.Trigger and tray.show())
        self.icon.show()

    def later(self, action, *args):
        self.runner.run.emit(lambda: action(*args))

    def visible(self):
        return self.icon.isSystemTrayAvailable()

    def draw(self, beside, texts, percent):
        self.icon.setToolTip("Download Manager\n" + texts[0])
        for item, text in zip(self.lines, texts):
            item.setText(text.replace("&", "&&"))       # one alone marks a shortcut
            item.setVisible(bool(text))

    def show(self):
        self.window.setWindowState(self.window.windowState() & ~self.qt.WindowMinimized)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def theme(self, choice):
        scheme = self.qt.ColorScheme
        self.app.styleHints().setColorScheme(
            {"light": scheme.Light, "dark": scheme.Dark}.get(choice, scheme.Unknown))


class Tray:
    """Works once the window exists. Until then, or if it fails, closing the window quits."""

    def __init__(self, engine, window, icon_path):
        self.engine, self.window, self.icon_path = engine, window, icon_path
        self.desk = None
        self.quitting = False
        self.told = False                    # whether it has said that closing isn't quitting
        window.events.before_show += self._start
        window.events.closing += self._closing

    def _start(self):
        """Runs on the window's own thread, the only one that may touch the window."""
        try:
            uses_qt = type(self.window.native).__module__.endswith(".qt")
            desk = (Qt if uses_qt else Gtk)(self, self.icon_path)
            desk.draw(*summary(self.engine.state()))
            self.desk = desk
        except Exception as e:
            print("icon:", e, file=sys.stderr)
            return
        self._theme(self.engine.settings["theme"])
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        # On its own thread, because the engine's lock could hold up the window.
        last = None
        while not self.engine.closed:
            latest = summary(self.engine.state())
            if latest != last:
                self.desk.later(self.desk.draw, *latest)
                last = latest
            time.sleep(1)

    def _closing(self):
        """Returning False keeps the app open."""
        if self.quitting or not self.desk or not self.desk.visible():
            return None
        self.window.hide()
        if not self.told:
            self.told = True
            linux.notify("Download Manager is still open", STILL_OPEN)
        return False

    def show(self):
        if self.desk:
            self.desk.later(self.desk.show)

    def quit(self):
        self.quitting = True
        # pywebview waits for the window to appear first, so waiting on its thread would be forever.
        threading.Thread(target=self.window.destroy, daemon=True).start()

    def theme(self, choice):
        if self.desk:
            self.desk.later(self._theme, choice)

    def _theme(self, choice):
        try:
            self.desk.theme(choice)
        except Exception as e:               # the page itself still changes
            print("theme:", e, file=sys.stderr)
