"""Entry point: python -m scrcpy_app."""

import argparse
import atexit
import os
import shutil
import sys

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from . import config
from .adb import Device
from .main_window import LauncherApp


def clean_cache_for_connected_device():
    serial = Device.connected_serial()
    if not serial:
        print("No active ADB device detected. Cannot clear cache.")
        return

    device_dir = config.device_cache_dir(serial)
    if os.path.exists(device_dir):
        try:
            shutil.rmtree(device_dir)
            print(f"Cleared cache directory: {device_dir}")
        except Exception as e:
            print(f"Failed to clear cache: {e}")
    else:
        print(f"No cache found for device: {serial}")


def main():
    parser = argparse.ArgumentParser(description="Scrcpy App Launcher")
    parser.add_argument(
        "--clean-cache",
        "-c",
        action="store_true",
        help="Clean the cache for the connected device",
    )
    cli_args, _ = parser.parse_known_args()

    if cli_args.clean_cache:
        clean_cache_for_connected_device()

    app = QApplication(sys.argv)
    app.setApplicationName("Scrcpy App Launcher")
    # Sets WM_CLASS so it matches the .desktop file (StartupWMClass).
    app.setDesktopFileName("scrcpy-app")

    if "breeze" in QIcon.themeSearchPaths():
        QIcon.setThemeName("breeze")

    window = LauncherApp()
    window.show()

    # Belt-and-braces wakelock release; the SignalWatcher handles the common
    # SIGINT/SIGTERM paths through the event loop.
    atexit.register(window.release_wakelock)

    def _excepthook(exc_type, exc_value, exc_tb):
        window.release_wakelock()
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook

    try:
        sys.exit(app.exec())
    finally:
        window.release_wakelock()


if __name__ == "__main__":
    main()
