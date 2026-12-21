"""Background worker threads: device monitoring and icon/label extraction."""

import os

from PyQt6.QtCore import QThread, pyqtSignal

from . import config
from .adb import Device
from .cache import AppCache
from .utils import derive_label

# Main class of the on-device extractor (see java/scrcpyapp/Main.java)
EXTRACTOR_MAIN_CLASS = "scrcpyapp.Main"


class DeviceMonitorThread(QThread):
    """Watches for device connections and loads the launchable app list."""

    device_status_changed = pyqtSignal(bool, str)  # (connected, serial)
    apps_loaded = pyqtSignal(list)  # cached apps: [{'package','label','icon_path'}]
    app_resolved = pyqtSignal(dict)  # placeholder for a not-yet-cached app
    packages_listed = pyqtSignal(list)  # all launchable package names

    POLL_INTERVAL_MS = 2000

    def __init__(self):
        super().__init__()
        self.running = True

    def run(self):
        connected = False
        while self.running:
            serial = Device.connected_serial()
            is_connected = serial is not None
            if is_connected != connected:
                connected = is_connected
                self.device_status_changed.emit(is_connected, serial or "")
                if is_connected:
                    self.load_apps(serial)
            self.msleep(self.POLL_INTERVAL_MS)

    def load_apps(self, serial):
        device = Device(serial)
        try:
            packages = device.launchable_packages()
        except Exception as e:
            print(f"Error querying activities: {e}")
            return
        if not packages:
            return

        cache = AppCache(config.device_cache_dir(serial))
        data = cache.load()

        cached_apps = []
        pending = []
        for pkg in packages:
            info = data.get(pkg) or {}
            icon_path = info.get("icon")
            if icon_path and os.path.exists(icon_path):
                cached_apps.append(
                    {
                        "package": pkg,
                        "label": info.get("label") or derive_label(pkg),
                        "icon_path": icon_path,
                    }
                )
            else:
                pending.append(pkg)

        if cached_apps:
            self.apps_loaded.emit(cached_apps)

        # Let the UI start the extractor restricted to these packages
        self.packages_listed.emit(packages)

        # Show placeholders right away; the extractor streams the real
        # localized labels and icons and replaces them when they arrive.
        for pkg in pending:
            if not self.running:
                break
            self.app_resolved.emit(
                {"package": pkg, "label": derive_label(pkg), "icon_path": ""}
            )


class IconFetcherThread(QThread):
    """Runs the on-device extractor and streams labels + icons back.

    The extractor prints one "Label: <pkg>\t<label>" line per app, then
    "Extracted: <pkg>" lines as it writes PNG icons on the device.
    """

    label_fetched = pyqtSignal(str, str)  # (package, localized label)
    icon_fetched = pyqtSignal(str, str)  # (package, local icon path)

    def __init__(self, device, device_cache_dir, allowed_packages=None):
        super().__init__()
        self.device = device
        self.cache_dir = device_cache_dir
        self.allowed_packages = set(allowed_packages) if allowed_packages else None
        self.running = True

    def _allowed(self, package):
        return self.allowed_packages is None or package in self.allowed_packages

    def run(self):
        jar_local = config.icon_jar_path()
        jar_remote = os.path.join(config.REMOTE_TMP_DIR, os.path.basename(jar_local))

        self.device.push(jar_local, config.REMOTE_TMP_DIR)
        proc = self.device.start_app_process(jar_remote, EXTRACTOR_MAIN_CLASS)

        for line in proc.stdout:
            if not self.running:
                break
            if line.startswith("Label:"):
                self._handle_label(line[len("Label:"):].strip())
            elif "Extracted:" in line:
                self._handle_extracted(line.split("Extracted:", 1)[1].strip())

    def _handle_label(self, payload):
        # Format: "<package>\t<label>"
        if "\t" not in payload:
            return
        package, label = payload.split("\t", 1)
        package, label = package.strip(), label.strip()
        if label and self._allowed(package):
            self.label_fetched.emit(package, label)

    def _handle_extracted(self, package):
        if not self._allowed(package):
            return

        local_icon = os.path.join(self.cache_dir, f"{package}.png")
        if not (os.path.exists(local_icon) and os.path.getsize(local_icon) > 0):
            self.device.pull(
                os.path.join(config.REMOTE_TMP_DIR, "ExtractedIcons", f"{package}.png"),
                local_icon,
            )
        if os.path.exists(local_icon):
            self.icon_fetched.emit(package, local_icon)
