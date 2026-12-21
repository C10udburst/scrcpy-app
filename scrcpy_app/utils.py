"""Small shared helpers: label fallbacks and icon rendering."""

import hashlib
import os

from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtCore import Qt

_GENERIC_SEGMENTS = ("android", "google", "app", "application")


def derive_label(package_name):
    """Placeholder label used only for display when the real label is unknown."""
    label_parts = package_name.split(".")
    label = label_parts[-1].capitalize() if label_parts else package_name
    if label.lower() in _GENERIC_SEGMENTS and len(label_parts) > 1:
        label = label_parts[-2].capitalize()
    return label


def get_launcher_icon(icon_path, label):
    """Load the cached icon, or draw a colored placeholder with the first letter."""
    if icon_path and os.path.exists(icon_path):
        return QIcon(icon_path)

    h = hashlib.md5(label.encode("utf-8")).hexdigest()
    color_hex = f"#{h[:6]}"

    icon_size = 64
    pixmap = QPixmap(icon_size, icon_size)
    pixmap.fill(QColor(color_hex))

    painter = QPainter(pixmap)
    painter.setPen(QColor("#2c3e50"))
    painter.drawRect(0, 0, icon_size - 1, icon_size - 1)

    painter.setPen(QColor("#ffffff"))
    font = painter.font()
    font.setPointSize(24)
    font.setBold(True)
    painter.setFont(font)

    letter = label[0].upper() if label else "?"
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, letter)
    painter.end()

    icon = QIcon()
    icon.addPixmap(pixmap)
    return icon
