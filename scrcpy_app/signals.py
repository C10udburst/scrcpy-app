"""Signal handling that works reliably with running QThreads.

Python's default SIGINT handling never reaches app.exec() while QThreads
are running (the interpreter only checks signals at bytecode boundaries of
the main thread). We route SIGINT/SIGTERM through a self-pipe watched by
the Qt event loop instead, so shutdown always runs.
"""

import os
import signal

from PyQt6.QtCore import QObject, QSocketNotifier, pyqtSignal

HANDLED_SIGNALS = (signal.SIGINT, signal.SIGTERM)


class SignalWatcher(QObject):
    """Emits `triggered` when SIGINT/SIGTERM arrives, from the event loop."""

    triggered = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._read_fd, self._write_fd = os.pipe()
        os.set_blocking(self._write_fd, False)
        signal.set_wakeup_fd(self._write_fd)
        for sig in HANDLED_SIGNALS:
            signal.signal(sig, self._ignore)
        self._notifier = QSocketNotifier(self._read_fd, QSocketNotifier.Type.Read)
        self._notifier.activated.connect(self._on_readable)

    @staticmethod
    def _ignore(signum, frame):
        # Actual shutdown happens in _on_readable via the event loop.
        pass

    def _on_readable(self, fd):
        try:
            data = os.read(fd, 64)
        except OSError:
            data = b""
        for sig in data:
            if sig in HANDLED_SIGNALS:
                self.triggered.emit(sig)
                return
