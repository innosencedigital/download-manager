# PyInstaller recipe for Download Manager. Run it through build.sh on a Mac or
# build_windows.py or build_linux.py, which set HAUL_*.
import os
import sys

root = os.path.dirname(SPECPATH)
version = os.environ.get("HAUL_VERSION", "0")
windows = sys.platform == "win32"
linux = sys.platform.startswith("linux")

a = Analysis(
    [os.path.join(SPECPATH, "start.py")],
    pathex=[root],
    datas=[(os.path.join(root, "haul", "web"), "haul/web"),
           (os.path.join(root, "build", "build.json"), "haul"),
           (os.path.join(root, "extension"), "extension")]
          + ([(os.path.join(SPECPATH, "icon.ico"), "packaging")] if windows else []),
    hiddenimports=["certifi"] + (["webview.platforms.qt"] if linux else []),
    excludes=["tkinter", "unittest", "test"] + (["gi"] if linux else []),
)

if windows:
    from PyInstaller.utils.win32 import versioninfo as v
    numbers = tuple(int(n) for n in (version.split(".") + ["0"] * 4)[:4])
    # Task Manager and notifications show the description as the app's name.
    about = v.VSVersionInfo(
        ffi=v.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[v.StringFileInfo([v.StringTable("080904B0", [
                  v.StringStruct("FileDescription", "Download Manager"),
                  v.StringStruct("ProductName", "Download Manager"),
                  v.StringStruct("FileVersion", version),
                  v.StringStruct("ProductVersion", version)])]),
              v.VarFileInfo([v.VarStruct("Translation", [0x0809, 1200])])])
    look = dict(console=False, upx=False, version=about, icon=os.path.join(SPECPATH, "icon.ico"))
    code = PYZ(a.pure)
    # One file that unpacks itself each time, and a folder for the installer, which opens faster.
    EXE(code, a.scripts, a.binaries, a.datas, [], name="Download-Manager-%s-portable" % version, **look)
    COLLECT(EXE(code, a.scripts, [], exclude_binaries=True, name="Download Manager", **look),
            a.binaries, a.datas, name="Download Manager", upx=False)
elif linux:
    # These belong to the person's own system, as its graphics drivers need matching ones. The
    # rest is for parts of Qt that the window doesn't use.
    system = ("libstdc++.", "libgcc_s.", "libwayland-", "libdrm.", "libgbm.", "libX11.", "libX11-xcb.",
              "libxcb.so", "libasound.", "libfontconfig.", "libfreetype.", "libexpat.", "libz.")
    unused = ("/Qt/qml/", "libqgtk3", "libgtk-3", "libgdk-3", "libgdk_pixbuf", "libatk", "libcairo",
              "libpango", "libepoxy", "devtools_resources", "/Qt/translations/", "virtualkeyboard",
              "libQt6VirtualKeyboard", "libavcodec", "libavformat", "libavutil", "libswresample",
              "libswscale") + tuple("libQt6" + part for part in (
                  "3D", "Charts", "DataVisualization", "Graphs", "Labs", "Location", "Multimedia",
                  "Pdf", "Quick3D", "QuickControls", "QuickDialogs", "QuickEffects", "QuickParticles",
                  "QuickShapes", "QuickTest", "QuickTimeline", "QuickVectorImage", "RemoteObjects",
                  "Scxml", "Sensors", "ShaderTools", "SpatialAudio", "StateMachine", "Test",
                  "TextToSpeech", "WebEngineQuick", "WebView"))

    def wanted(name):
        return not os.path.basename(name).startswith(system) and (
            name.endswith("/en-US.pak") or not any(part in name for part in unused))

    a.binaries = [entry for entry in a.binaries if wanted(entry[0])]
    a.datas = [entry for entry in a.datas if wanted(entry[0])]
    # build_linux.py turns this folder into an AppImage.
    COLLECT(EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="Download Manager",
                console=True, upx=False),
            a.binaries, a.datas, name="Download Manager", upx=False)
else:
    exe = EXE(
        PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="Download Manager", console=False, upx=False,
        codesign_identity=os.environ.get("HAUL_SIGN_ID") or None,
        entitlements_file=os.path.join(SPECPATH, "entitlements.plist"),
    )
    files = COLLECT(exe, a.binaries, a.datas, name="Download Manager", upx=False)
    app = BUNDLE(
        files, name="Download Manager.app", bundle_identifier="local.haul.app", version=version,
        icon=os.environ.get("HAUL_ICON") or None,
        info_plist={
            "CFBundleShortVersionString": version,
            "LSMinimumSystemVersion": os.environ.get("HAUL_MIN_MACOS", "11.0"),
            "LSApplicationCategoryType": "public.app-category.utilities",
            "NSHighResolutionCapable": True,
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
            "NSDownloadsFolderUsageDescription": "Download Manager saves your downloads here.",
        },
    )
