"""The main launcher window."""

import os
import shutil
import subprocess

from PyQt6.QtCore import QSize, Qt, QSortFilterProxyModel, QTimer
from PyQt6.QtGui import QStandardItem, QStandardItemModel, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListView,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QLineEdit,
)

from . import config
from .adb import Device
from .cache import AppCache
from .signals import SignalWatcher
from .threads import DeviceMonitorThread, IconFetcherThread
from .utils import derive_label, get_launcher_icon


class LauncherApp(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Scrcpy App Launcher")
        self.resize(720, 520)
        self.setMinimumWidth(650)

        self.stacked_widget = QStackedWidget()
        self.setCentralWidget(self.stacked_widget)

        # Data model and search proxy (must exist before screens are built)
        self.model = QStandardItemModel()
        self.proxy_model = QSortFilterProxyModel()
        self.proxy_model.setSourceModel(self.model)
        self.proxy_model.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy_model.setFilterKeyColumn(0)

        self._build_connection_screen()
        self._build_launcher_screen()

        self.list_view.setModel(self.proxy_model)
        self.list_view.clicked.connect(self.on_item_clicked)
        self.list_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_view.customContextMenuRequested.connect(self.on_app_context_menu)

        # UI state
        self.displayed_packages = {}
        self.device = None
        self.icon_fetcher = None
        self.stay_on_applied = False

        # Restore saved wakelock preference
        self.wakelock_action.blockSignals(True)
        self.wakelock_action.setChecked(config.load_config().get("wakelock", False))
        self.wakelock_action.blockSignals(False)

        # Reliable Ctrl+C / kill handling
        self.signal_watcher = SignalWatcher(self)
        self.signal_watcher.triggered.connect(self._on_shutdown_signal)

        # Background device monitor
        self.monitor_thread = DeviceMonitorThread()
        self.monitor_thread.device_status_changed.connect(self.on_device_status_changed)
        self.monitor_thread.apps_loaded.connect(self.on_apps_loaded)
        self.monitor_thread.app_resolved.connect(self.on_app_resolved)
        self.monitor_thread.packages_listed.connect(self.on_packages_listed)
        self.monitor_thread.start()

    # -- UI construction -----------------------------------------------------

    def _build_connection_screen(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("🔌 Waiting for Android Device...")
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(
            "Connect your device via USB or network, and make sure "
            "USB debugging is enabled."
        )
        subtitle.setStyleSheet("font-size: 13px; margin-top: 10px;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        self.stacked_widget.addWidget(widget)

    def _build_launcher_screen(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 Search apps by name or package...")
        self.search_bar.setStyleSheet(
            """
            QLineEdit {
                border-radius: 6px;
                padding: 8px 14px;
                font-size: 14px;
            }
        """
        )

        search_hbox = QHBoxLayout()
        search_hbox.addWidget(self.search_bar)

        self.overflow_btn = QToolButton()
        self.overflow_btn.setText("⋮")
        self.overflow_btn.setToolTip("Options")
        self.overflow_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.overflow_btn.setFixedSize(28, 28)
        overflow_menu = QMenu(self.overflow_btn)
        self.wakelock_action = overflow_menu.addAction(
            "Keep screen awake while connected (wakelock)"
        )
        self.wakelock_action.setCheckable(True)
        self.wakelock_action.toggled.connect(self.on_wakelock_toggled)
        overflow_menu.addSeparator()
        clear_cache_action = overflow_menu.addAction("Clear icon cache...")
        clear_cache_action.triggered.connect(self.on_clear_cache_clicked)
        self.overflow_btn.setMenu(overflow_menu)
        search_hbox.addWidget(self.overflow_btn)
        layout.addLayout(search_hbox)

        self.list_view = QListView()
        self.list_view.setViewMode(QListView.ViewMode.IconMode)
        self.list_view.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_view.setMovement(QListView.Movement.Static)
        self.list_view.setSpacing(15)
        self.list_view.setIconSize(QSize(64, 64))
        self.list_view.setGridSize(QSize(100, 110))
        layout.addWidget(self.list_view)

        self.status_bar = QLabel("Disconnected")
        self.status_bar.setStyleSheet("color: #7f8c8d; font-size: 11px; padding: 4px;")
        layout.addWidget(self.status_bar)

        self.search_bar.textChanged.connect(self.proxy_model.setFilterFixedString)
        self.stacked_widget.addWidget(widget)

    # -- device connection ----------------------------------------------------

    def on_device_status_changed(self, connected, serial):
        if connected:
            self.device = Device(serial)
            self.stacked_widget.setCurrentIndex(1)
            self.status_bar.setText(
                f"Connected: Device ({serial})" if serial else "Connected: Device"
            )
            if self.wakelock_action.isChecked():
                self.set_screen_stay_on(True)
        else:
            self.release_wakelock()
            self.stacked_widget.setCurrentIndex(0)
            self.status_bar.setText("Disconnected")
            self.model.clear()
            self.displayed_packages.clear()
            self._stop_icon_fetcher()
            self.device = None

    def on_packages_listed(self, packages):
        if not self.device:
            return

        cache_dir = config.device_cache_dir(self.device.serial)
        os.makedirs(cache_dir, exist_ok=True)
        self._stop_icon_fetcher()

        self.icon_fetcher = IconFetcherThread(
            self.device, cache_dir, allowed_packages=packages
        )
        self.icon_fetcher.icon_fetched.connect(self.on_icon_fetched)
        self.icon_fetcher.label_fetched.connect(self.on_label_fetched)
        self.icon_fetcher.start()

    def _stop_icon_fetcher(self):
        try:
            if self.icon_fetcher and self.icon_fetcher.isRunning():
                self.icon_fetcher.running = False
                self.icon_fetcher.wait(1000)
        except Exception:
            pass
        self.icon_fetcher = None

    # -- wakelock ---------------------------------------------------------------

    def on_wakelock_toggled(self, checked):
        applied = self.set_screen_stay_on(checked)
        config.save_config(wakelock=checked and applied)

    def set_screen_stay_on(self, enabled):
        if not self.device:
            return False
        applied = self.device.set_stay_on(enabled)
        self.stay_on_applied = enabled and applied
        return applied

    def release_wakelock(self):
        """Release the wakelock if we applied it; safe to call repeatedly."""
        if not self.stay_on_applied:
            return
        try:
            self.set_screen_stay_on(False)
            print("Wakelock released", flush=True)
        except Exception as e:
            print(f"Error releasing wakelock: {e}", flush=True)
            # Retry once without an explicit serial (default device)
            try:
                subprocess.run(
                    ["adb", "shell", "svc", "power", "stayon", "false"],
                    capture_output=True,
                    timeout=5,
                )
                print("Wakelock released (fallback)", flush=True)
            except Exception:
                pass
        finally:
            self.stay_on_applied = False

    # -- cache --------------------------------------------------------------------

    def _cache(self):
        serial = self.device.serial if self.device else ""
        return AppCache(config.device_cache_dir(serial))

    def on_clear_cache_clicked(self):
        reply = QMessageBox.warning(
            self,
            "Clear Cache",
            "Clear icon cache for connected device?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.clear_cache()

    def clear_cache(self):
        serial = self.device.serial if self.device else None
        if not serial:
            print("No device serial available; cannot clear device cache.")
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

    # -- extractor streams ---------------------------------------------------------

    def on_icon_fetched(self, package, local_icon_path):
        entry = self._cache().update(package, icon=local_icon_path)
        self.add_or_update_app_item(
            package, entry.get("label") or derive_label(package), local_icon_path
        )

    def on_label_fetched(self, package, label):
        entry = self._cache().update(package, label=label)
        # Icon may not have arrived yet
        self.add_or_update_app_item(package, label, entry.get("icon", ""))

    # -- app list model ----------------------------------------------------------------

    def add_or_update_app_item(self, package, label, icon_path):
        icon = get_launcher_icon(icon_path, label)

        if package in self.displayed_packages:
            item = self.displayed_packages[package]
            item.setText(label)
            item.setIcon(icon)
        else:
            item = QStandardItem(icon, label)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            )
            item.setData(package, Qt.ItemDataRole.UserRole)
            self.model.appendRow(item)
            self.displayed_packages[package] = item

        self.proxy_model.sort(0, Qt.SortOrder.AscendingOrder)

    def on_apps_loaded(self, apps_list):
        for app in apps_list:
            self.add_or_update_app_item(app["package"], app["label"], app["icon_path"])

    def on_app_resolved(self, app):
        self.add_or_update_app_item(app["package"], app["label"], app["icon_path"])

    def package_from_index(self, view_index):
        source_index = self.proxy_model.mapToSource(view_index)
        item = self.model.itemFromIndex(source_index)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    # -- launching -----------------------------------------------------------------------

    def on_item_clicked(self, index):
        self.launch_app(self.package_from_index(index))

    def launch_app(self, package):
        if not package or not self.device:
            return

        if self.device.is_app_running(package):
            QMessageBox.information(
                self,
                "App Already Open",
                f"{package} is already running on the device.\n"
                "Android does not allow a second instance. Kill it first if needed.",
            )
            return

        print(f"Launching {package} via scrcpy...")
        cmd = [
            "scrcpy",
            "--new-display",
            "--flex-display",
            "--no-vd-system-decorations",
            f"--start-app={package}",
            "--keep-active",
        ]
        try:
            subprocess.Popen(cmd)
        except Exception as e:
            print(f"Error launching scrcpy: {e}")

    # -- context menu actions ---------------------------------------------------------------

    def on_app_context_menu(self, pos):
        index = self.list_view.indexAt(pos)
        if not index.isValid():
            return
        self.list_view.setCurrentIndex(index)
        package = self.package_from_index(index)
        if not package or not self.device:
            return

        running = self.device.is_app_running(package)

        menu = QMenu(self)
        open_action = menu.addAction("Open")
        kill_action = menu.addAction("Kill")
        kill_action.setEnabled(running)
        menu.addSeparator()
        export_action = menu.addAction("Export APK(s)...")
        uninstall_action = menu.addAction("Uninstall")

        action = menu.exec(self.list_view.viewport().mapToGlobal(pos))
        if action == open_action:
            self.launch_app(package)
        elif action == kill_action:
            self.kill_app(package)
        elif action == export_action:
            self.export_apks(package)
        elif action == uninstall_action:
            self.uninstall_app(package)

    def kill_app(self, package):
        if not self.device:
            return
        try:
            self.device.force_stop(package)
            print(f"Killed {package}")
        except Exception as e:
            print(f"Error killing {package}: {e}")

    def uninstall_app(self, package):
        if not self.device:
            return

        item = self.displayed_packages.get(package)
        label = item.text() if item else package
        reply = QMessageBox.warning(
            self,
            "Uninstall App",
            f"Uninstall {label} ({package}) from the device?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            self.device.uninstall(package)
        except Exception as e:
            QMessageBox.warning(
                self, "Uninstall Failed", f"Could not uninstall {package}:\n{e}"
            )
            return

        # Remove from UI and cache
        if item is not None:
            for row in range(self.model.rowCount()):
                model_item = self.model.item(row)
                if model_item and model_item.data(Qt.ItemDataRole.UserRole) == package:
                    icon_path = model_item.data(Qt.ItemDataRole.UserRole + 1)
                    self.model.removeRow(row)
                    if icon_path:
                        try:
                            os.remove(icon_path)
                        except Exception:
                            pass
                    break
        self.displayed_packages.pop(package, None)
        self._cache().remove(package)
        print(f"Uninstalled {package}")

    def export_apks(self, package):
        if not self.device:
            return

        try:
            remote_paths = self.device.apk_paths(package)
        except Exception as e:
            QMessageBox.warning(
                self, "Export Failed", f"Could not list APKs for {package}:\n{e}"
            )
            return

        if not remote_paths:
            QMessageBox.warning(self, "Export Failed", f"No APK paths found for {package}.")
            return

        directory = QFileDialog.getExistingDirectory(
            self, "Select folder to save APK(s)", os.path.expanduser("~/Downloads")
        )
        if not directory:
            return

        saved = []
        for remote in remote_paths:
            local = os.path.join(directory, os.path.basename(remote))
            try:
                self.device.pull(remote, local)
                if os.path.exists(local):
                    saved.append(local)
            except Exception as e:
                print(f"Error pulling {remote}: {e}")

        if saved:
            QMessageBox.information(
                self, "Export Complete", f"Saved {len(saved)} file(s) to:\n{directory}"
            )
        else:
            QMessageBox.warning(self, "Export Failed", f"Failed to pull APKs for {package}.")

    # -- shutdown -------------------------------------------------------------------------

    def _on_shutdown_signal(self, signum):
        print("Shutdown signal received, exiting...", flush=True)
        # Release the device wakelock immediately, before anything else can hang
        self.release_wakelock()
        # Qt teardown can hang in exotic environments (nested mount/user
        # namespaces); force-exit after 3s as a last resort.
        QTimer.singleShot(3000, lambda: os._exit(0))
        self.close()
        QApplication.instance().quit()

    def closeEvent(self, event):
        self.release_wakelock()
        self._stop_icon_fetcher()
        self.monitor_thread.running = False
        self.monitor_thread.wait()
        super().closeEvent(event)
