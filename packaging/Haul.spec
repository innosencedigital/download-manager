# PyInstaller recipe for Download Manager.app. Run it through build.sh, which sets HAUL_*.
import os

root = os.path.dirname(SPECPATH)
version = os.environ.get("HAUL_VERSION", "0")

a = Analysis(
    [os.path.join(SPECPATH, "start.py")],
    pathex=[root],
    datas=[(os.path.join(root, "haul", "web"), "haul/web"),
           (os.path.join(root, "build", "build.json"), "haul"),
           (os.path.join(root, "extension"), "extension")],
    hiddenimports=["certifi"],
    excludes=["tkinter", "unittest", "test"],
)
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
