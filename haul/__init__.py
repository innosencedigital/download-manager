"""Download Manager, a download manager for macOS, Windows and Linux."""
import json
import os


def read_about(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "build.json")):
    """The version and when it was made. The build writes the file; from source there is none."""
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"version": "", "time": None, "released": False}


ABOUT = read_about()
