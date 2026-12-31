"""The icon in the Windows notification area, which stays when the window is closed.

It does the job menubar.py does on a Mac, with the same wording. It also shows the message
when a download finishes, and gives the title bar the chosen light or dark look.
"""
import sys
import threading
import time

from . import windows
from .menubar import SHOWN, summary

STILL_OPEN = ("Downloads carry on while the window is closed. To open it again or quit, "
              "click this icon. It may be behind the arrow beside the clock.")


class Tray:
    """Works once the window exists. Until then, or if it fails, closing the window quits."""

    def __init__(self, engine, window, icon_path):
        self.engine, self.window, self.icon_path = engine, window, icon_path
        self.form = self.icon = None
        self.quitting = False
        self.told = False                    # whether it has said that closing isn't quitting
        window.events.before_show += self._start

    def _start(self):
        """Runs on the window's own thread, the only one that may touch the window."""
        self.form = self.window.native
        self._dark_or_light(self.engine.settings["theme"])
        try:
            self._add_icon()
        except Exception as e:
            print("notification area:", e, file=sys.stderr)

    def _add_icon(self):
        import clr
        clr.AddReference("System.Drawing")
        clr.AddReference("System.Windows.Forms")
        from System.Drawing import Icon
        from System.Windows.Forms import (ContextMenuStrip, MouseButtons, NotifyIcon,
                                          SystemInformation, ToolStripMenuItem, ToolStripSeparator)

        menu = ContextMenuStrip()

        def line(text, action):
            item = ToolStripMenuItem(text)
            item.Click += lambda sender, event: action()
            menu.Items.Add(item)
            return item

        line("Open Download Manager", self.show)
        menu.Items.Add(ToolStripSeparator())
        lines = [line("", self.show) for _ in range(SHOWN + 3)]
        menu.Items.Add(ToolStripSeparator())
        line("Quit Download Manager", self.quit)

        icon = NotifyIcon()
        icon.Icon = Icon(self.icon_path, SystemInformation.SmallIconSize)
        icon.ContextMenuStrip = menu

        def clicked(sender, event):
            if event.Button == MouseButtons.Left:
                self.show()

        icon.MouseClick += clicked
        icon.BalloonTipClicked += lambda sender, event: self.show()

        def draw(beside, texts, percent):
            icon.Text = ("Download Manager\n" + texts[0])[:63]      # the most Windows allows
            for item, text in zip(lines, texts):
                item.Text = text.replace("&", "&&")                 # one alone marks a shortcut
                item.Visible = bool(text)

        def watch():
            # On its own thread, because the engine's lock could hold up the window.
            last = None
            while not self.engine.closed:
                latest = summary(self.engine.state())
                if latest != last:
                    self._later(draw, *latest)
                    last = latest
                time.sleep(1)

        draw(*summary(self.engine.state()))
        icon.Visible = True
        self.icon = icon
        self.form.FormClosed += self._closed
        # Last, so that closing still quits if there is no icon to come back from.
        self.form.FormClosing += self._closing
        threading.Thread(target=watch, daemon=True).start()

    def _later(self, action, *args):
        """Run something on the window's thread, without waiting for it."""
        from System import Action

        def run():
            try:
                action(*args)
            except Exception as e:
                print("window:", e, file=sys.stderr)

        try:
            self.form.BeginInvoke(Action(run))
        except Exception:
            pass                             # the window has gone, so the app is quitting

    def _closing(self, sender, event):
        from System.Windows.Forms import CloseReason
        # Anything but the person closing it, such as Windows shutting down, must go ahead.
        if self.quitting or event.CloseReason != CloseReason.UserClosing:
            return
        event.Cancel = True
        self.form.Hide()
        if not self.told:
            self.told = True
            self._say("Download Manager is still open", STILL_OPEN)

    def _closed(self, sender, event):
        self.icon.Visible = False            # or it stays until the pointer passes over it
        self.icon.Dispose()
        self.engine.close()                  # Windows may end the app before main() gets to it

    def _say(self, title, text):
        from System.Windows.Forms import ToolTipIcon
        self.icon.ShowBalloonTip(5000, title, text, getattr(ToolTipIcon, "None"))

    def notify(self, title, text):
        if self.icon:
            self._later(self._say, title, text[:200])

    def show(self):
        if self.form:
            self._later(self._show)

    def _show(self):
        from System.Windows.Forms import FormWindowState
        self.form.Show()
        if self.form.WindowState == FormWindowState.Minimized:
            windows.show_window(self.form.Handle.ToInt64(), 9)      # maximised again, if it was
        self.form.TopMost = True             # Windows may refuse Activate, but not this
        self.form.TopMost = False
        self.form.Activate()

    def quit(self):
        self.quitting = True
        self._later(self.form.Close)

    def theme(self, choice):
        if self.form:
            self._later(self._dark_or_light, choice)

    def _dark_or_light(self, choice):
        """pywebview follows Windows, and checks again whenever a Windows setting changes."""
        try:
            follow = type(self.form).is_dark_theme
            self.form.is_dark_theme = lambda: (
                follow(self.form) if choice == "system" else choice == "dark")
            self.form.update_title_bar_theme()
        except Exception as e:               # the page itself still changes
            print("title bar:", e, file=sys.stderr)

    def allow_paste(self):
        """Turn on the right-click menu, which has Paste for links. pywebview turns it off."""
        def apply():
            self.form.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True
        self._later(apply)
