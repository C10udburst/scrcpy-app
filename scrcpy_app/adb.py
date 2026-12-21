"""Thin wrapper around the adb command line for one device."""

import re
import subprocess

from . import config


class AdbError(RuntimeError):
    """Raised when an adb operation fails or returns unexpected output."""


class Device:
    """All interactions with a single Android device via adb."""

    def __init__(self, serial=None):
        self.serial = serial

    # -- low level ---------------------------------------------------------

    def _cmd(self, *args):
        base = ["adb"]
        if self.serial:
            base += ["-s", self.serial]
        return base + list(args)

    @staticmethod
    def _run(cmd, timeout=10):
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

    # -- connection --------------------------------------------------------

    @staticmethod
    def connected_serial(timeout=2):
        """Return the serial of the attached device, or None if not connected."""
        try:
            state = Device._run(["adb", "get-state"], timeout=timeout).stdout.strip()
            if state != "device":
                return None
            return Device._run(["adb", "get-serialno"], timeout=timeout).stdout.strip()
        except Exception:
            return None

    # -- package information -----------------------------------------------

    def launchable_packages(self):
        """Packages exposing a MAIN/LAUNCHER activity, in query order."""
        cmd = self._cmd(
            "shell",
            "cmd",
            "package",
            "query-activities",
            "-a",
            "android.intent.action.MAIN",
            "-c",
            "android.intent.category.LAUNCHER",
        )
        output = self._run(cmd, timeout=5).stdout

        packages = []
        for block in output.split("Activity #")[1:]:
            match = re.search(r"packageName=([a-zA-Z0-9_.]+)", block) or re.search(
                r"packageName:\s*([a-zA-Z0-9_.]+)", block
            )
            if match:
                packages.append(match.group(1))
        return list(dict.fromkeys(packages))

    def apk_paths(self, package):
        """Remote paths of all APKs (base + splits) for a package."""
        res = self._run(self._cmd("shell", "pm", "path", package), timeout=10)
        return [
            line.strip()[len("package:"):]
            for line in (res.stdout or "").splitlines()
            if line.strip().startswith("package:")
        ]

    # -- app lifecycle -------------------------------------------------------

    def is_app_running(self, package):
        try:
            res = self._run(self._cmd("shell", "pidof", package), timeout=3)
            return bool(res.stdout.strip())
        except Exception:
            return False

    def force_stop(self, package):
        self._run(self._cmd("shell", "am", "force-stop", package), timeout=5)

    def uninstall(self, package):
        res = self._run(self._cmd("uninstall", package), timeout=30)
        if "Success" not in (res.stdout or ""):
            raise AdbError((res.stdout or res.stderr or "unknown error").strip())

    # -- power ---------------------------------------------------------------

    def set_stay_on(self, enabled):
        """Keep the device screen awake ('svc power stayon') so scrcpy sessions survive."""
        res = self._run(
            self._cmd("shell", "svc", "power", "stayon", "true" if enabled else "false"),
            timeout=5,
        )
        if res.returncode != 0:
            raise AdbError(
                (res.stderr or res.stdout or f"exit {res.returncode}").strip()
            )
        return True

    # -- file transfer / on-device processes -----------------------------------

    def push(self, local_path, remote_dir):
        subprocess.run(self._cmd("push", local_path, remote_dir), capture_output=True)

    def pull(self, remote_path, local_path):
        subprocess.run(self._cmd("pull", remote_path, local_path), capture_output=True)

    def start_app_process(self, jar_remote_path, main_class):
        """Run an on-device Java class via app_process, streaming its stdout."""
        cmd = self._cmd(
            "shell",
            f"CLASSPATH={jar_remote_path} app_process {config.REMOTE_TMP_DIR} {main_class}",
        )
        return subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
