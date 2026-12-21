"""Filesystem paths and persisted user preferences."""

import json
import os

CACHE_DIR = "/tmp/scrcpy-app-cache"
CONFIG_FILE = os.path.expanduser("~/.config/scrcpy-app/config.json")
REMOTE_TMP_DIR = "/data/local/tmp"
ICON_JAR_NAME = "icon-extractor.jar"


def icon_jar_path():
    """Locate icon-extractor.jar.

    Packaged builds set SCRCPY_APP_JAR via the wrapper; in development we
    fall back to the repository root next to this package.
    """
    env_path = os.environ.get("SCRCPY_APP_JAR")
    if env_path:
        return env_path
    package_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(package_dir), ICON_JAR_NAME)


def safe_serial(serial):
    """Filesystem-safe form of a device serial."""
    cleaned = "".join(c for c in (serial or "") if c.isalnum() or c in ("-", "_"))
    return cleaned or "default"


def device_cache_dir(serial):
    return os.path.join(CACHE_DIR, safe_serial(serial))


def load_config():
    try:
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(**updates):
    try:
        config = load_config()
        config.update(updates)
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2)
    except Exception:
        pass
