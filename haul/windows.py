"""What Windows needs done differently, using only the standard library.

Only imported on Windows. macOS equivalents are beside the calls to these.
"""
import contextlib
import ctypes
import msvcrt
import os
import time
import uuid
from ctypes import wintypes as w

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)
HRESULT, PTR = ctypes.HRESULT, ctypes.c_void_p          # an HRESULT raises OSError if it failed


def declare(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f


create_file = declare(kernel32, "CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, PTR,
                      w.DWORD, w.DWORD, w.HANDLE)
device_control = declare(kernel32, "DeviceIoControl", w.BOOL, w.HANDLE, w.DWORD, PTR, w.DWORD,
                         PTR, w.DWORD, ctypes.POINTER(w.DWORD), PTR)
drive_type = declare(kernel32, "GetDriveTypeW", w.UINT, w.LPCWSTR)
execution_state = declare(kernel32, "SetThreadExecutionState", w.DWORD, w.DWORD)
create_mutex = declare(kernel32, "CreateMutexW", w.HANDLE, PTR, w.BOOL, w.LPCWSTR)
co_start = declare(ole32, "CoInitializeEx", ctypes.c_long, PTR, w.DWORD)
co_end = declare(ole32, "CoUninitialize", None)
co_create = declare(ole32, "CoCreateInstance", HRESULT, PTR, PTR, w.DWORD, PTR, ctypes.POINTER(PTR))
co_free = declare(ole32, "CoTaskMemFree", None, PTR)
known_folder = declare(shell32, "SHGetKnownFolderPath", HRESULT, PTR, w.DWORD, w.HANDLE,
                       ctypes.POINTER(PTR))
parse_name = declare(shell32, "SHParseDisplayName", HRESULT, w.LPCWSTR, PTR, ctypes.POINTER(PTR),
                     w.ULONG, PTR)
select_items = declare(shell32, "SHOpenFolderAndSelectItems", HRESULT, PTR, w.UINT, PTR, w.DWORD)
item_from_name = declare(shell32, "SHCreateItemFromParsingName", HRESULT, w.LPCWSTR, PTR, PTR,
                         ctypes.POINTER(PTR))
foreground = declare(user32, "GetForegroundWindow", w.HWND)
window_process = declare(user32, "GetWindowThreadProcessId", w.DWORD, w.HWND,
                         ctypes.POINTER(w.DWORD))
allow_foreground = declare(user32, "AllowSetForegroundWindow", w.BOOL, w.DWORD)
show_window = declare(user32, "ShowWindow", w.BOOL, w.HWND, ctypes.c_int)
message_box = declare(user32, "MessageBoxW", ctypes.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)


def guid(text):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


@contextlib.contextmanager
def com():
    """The Windows shell needs this on each thread that uses it."""
    ready = co_start(None, 2 | 4) >= 0                  # one thread at a time, no old DDE
    try:
        yield
    finally:
        if ready:
            co_end()


# ---------------------------------------------------------------- files

def open_part(path):
    """Open an unfinished file, creating it if needed, so that it can still be renamed.

    os.open() would lock its name until it is closed.
    """
    read_write, share_all, open_or_create = 0xC0000000, 1 | 2 | 4, 4
    handle = create_file(path, read_write, share_all, None, open_or_create, 0x80, None)
    if handle in (None, PTR(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    # Sparse, or the first write to a late part would wait while Windows fills everything
    # before it with zeros. Drives that can't do this still work.
    device_control(handle, 0x900C4, None, 0, None, 0, ctypes.byref(w.DWORD()), None)
    return msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)


def patiently(action, *args):
    """Rename or delete a file, waiting up to a second for whatever has it open.

    Virus scanners and Windows Search open new files for a moment.
    """
    for wait in (.05, .1, .2, .4, None):
        try:
            return action(*args)
        except PermissionError as e:
            if wait is None or getattr(e, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(wait)


def mark_from_web(path):
    """What browsers do, so that Windows checks programs before opening them."""
    try:
        with open(path + ":Zone.Identifier", "w") as f:
            f.write("[ZoneTransfer]\nZoneId=3\n")
    except OSError:
        pass                                            # the drive has nowhere to keep it


class FileOperation(ctypes.Structure):
    if ctypes.sizeof(PTR) == 4:
        _pack_ = 1
    _fields_ = [("hwnd", w.HWND), ("what", w.UINT), ("source", PTR), ("target", PTR),
                ("flags", w.WORD), ("aborted", w.BOOL), ("names", PTR), ("title", w.LPCWSTR)]


def has_bin(path):
    """Memory sticks and network drives have none, and Windows would delete the file for good."""
    return drive_type(os.path.join(os.path.splitdrive(path)[0], "\\")) == 3


def recycle(path):
    """Move a file to the Recycle Bin. Whether it went.

    Windows asks first if the file is too big for the Recycle Bin, so this can take a while.
    """
    name = ctypes.create_unicode_buffer(path + "\0")    # a list of names, ended by a second null
    undo, no_confirm, silent, no_errors, warn = 0x40, 0x10, 0x4, 0x400, 0x4000
    job = FileOperation(what=3, source=ctypes.cast(name, PTR),
                        flags=undo | no_confirm | silent | no_errors | warn)
    with com():
        failed = shell32.SHFileOperationW(ctypes.byref(job))
    return not failed and not job.aborted


def downloads_folder():
    """Wherever Windows keeps Downloads, as people can move it to another drive."""
    found = PTR()
    try:
        known_folder(guid("374DE290-123F-4565-9164-39C4925E467B"), 0, None, ctypes.byref(found))
        return ctypes.wstring_at(found.value)
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Downloads")
    finally:
        co_free(found)


# ---------------------------------------------------------------- the desktop

def reveal(path):
    """Open File Explorer with this file or folder selected."""
    with com():
        item = PTR()
        parse_name(path, None, ctypes.byref(item), 0, None)
        try:
            select_items(item, 0, None, 0)
        finally:
            co_free(item)


def method(obj, position, *args):
    """Call a COM object's method by its position in the interface."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(PTR))).contents
    kind = ctypes.WINFUNCTYPE(HRESULT, PTR, *[type(a) for a in args])
    return kind(table[position])(obj, *args)


def release(obj):
    if obj:
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(PTR))).contents
        ctypes.WINFUNCTYPE(w.ULONG, PTR)(table[2])(obj)


def own_window():
    """The app's window if it is in front, so a dialog can sit on top of it."""
    hwnd, pid = foreground(), w.DWORD()
    window_process(hwnd, ctypes.byref(pid))
    return hwnd if pid.value == os.getpid() else None


def choose_folder(start, title):
    """Ask for a folder. None if the person cancels."""
    shell_item = guid("43826D1E-E718-42EE-BC55-A1E261C37BFE")
    dialog, folder, chosen, text = PTR(), PTR(), PTR(), PTR()
    with com():
        try:
            co_create(guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7"), None, 1,
                      guid("D57C7288-D4AD-4768-BE02-9D969532D960"), ctypes.byref(dialog))
            method(dialog, 9, w.DWORD(0x20 | 0x40 | 0x8))        # SetOptions: real folders only
            method(dialog, 17, w.LPCWSTR(title))                 # SetTitle
            if os.path.isdir(start):
                item_from_name(start, None, shell_item, ctypes.byref(folder))
                method(dialog, 12, folder)                       # SetFolder
            try:
                method(dialog, 3, w.HWND(own_window()))          # Show
            except OSError as e:
                if e.winerror & 0xFFFFFFFF == 0x800704C7:        # cancelled
                    return None
                raise
            method(dialog, 20, ctypes.pointer(chosen))           # GetResult
            method(chosen, 5, w.DWORD(0x80058000), ctypes.pointer(text))      # GetDisplayName
            return ctypes.wstring_at(text.value)
        finally:
            co_free(text)
            for obj in (chosen, folder, dialog):
                release(obj)


def keep_awake(on):
    """Stop the PC going to sleep. Lasts as long as the thread that called it, or until
    the same thread turns it off."""
    execution_state(0x80000000 | bool(on))


def mark_open():
    """Lets the uninstaller see that the app is open. Lasts until the app ends."""
    create_mutex(None, False, "DownloadManagerIsOpen")


def alert(title, message):
    message_box(None, message, title, 0x10 | 0x10000)            # error icon, in front


def let_others_come_forward():
    """Let the copy that is already running put its window in front of this one."""
    allow_foreground(0xFFFFFFFF)
