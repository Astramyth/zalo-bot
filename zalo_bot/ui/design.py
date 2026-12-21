"""Shared controls and scalable outline icons for the desktop UI."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QComboBox, QFrame, QLabel, QPushButton, QVBoxLayout

MINT = "#087750"
BLUE = "#175BD3"
CORAL = "#BF303A"
AMBER = "#935510"
LILAC = "#5452A3"
MUTED = "#56667C"
TONES = {
    "mint": (MINT, "#E4F6ED"), "blue": (BLUE, "#EAF2FF"), "amber": (AMBER, "#FFF3DC"),
    "red": (CORAL, "#FEECEE"), "purple": (LILAC, "#EFEEFC"), "gray": (MUTED, "#EDF1F6")
}
PATHS = {
    "plus": "M12 4v16M4 12h16",
    "home": "M3 3h7v10H3z M14 3h7v6h-7z M3 17h7v4H3z M14 13h7v8h-7z",
    "send": "M21 3 3 10l8 3 3 8z M11 13 21 3",
    "calendar": "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2z M3 10h18 M8 3v4m8-4v4 M8 14h1m3 0h1m3 0h1m-9 3h1m3 0h1",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2",
    "history": "M3 5v5h5 M3 10a9 9 0 1 1 2 8 M12 7v5l3 2",
    "plug": "M9 3v5m6-5v5M5 8h14M7 8v4a5 5 0 0 0 10 0V8M12 17v4",
    "user": "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2q0-5 8-5t8 5v2",
    "tick": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
    "cross": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M9 9l6 6m0-6-6 6",
    "alert": "M10.5 4q1.5-2.5 3 0l8 14q1 2-1.5 2H4q-2.5 0-1.5-2zM12 9v4m0 3v.1",
    "refresh": "M20 4v6h-6 M4 20v-6h6 M20 10a8 8 0 0 0-15-2 M4 14a8 8 0 0 0 15 2",
    "external": "M14 4h6v6 M20 4 10 14 M10 5H5q-1 0-1 1v13q0 1 1 1h13q1 0 1-1v-5",
    "chat": "M5 17a9 9 0 1 1 4 3l-6 1z M8 11h8m-8 4h5",
    "sheet": "M5 2h10l4 4v16H5z M14 2v5h5M8 11h8v7H8zM8 14.5h8M12 11v7",
    "group": "M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M3 20v-1q0-4 7-4t7 4v1M17 5q5 3 0 6m2 4q3 1 3 5",
    "next": "M9 5l7 7-7 7",
    "down": "M5 9l7 7 7-7",
    "copy": "M8 8h13v13H8z M15 5V3H3v12h2",
    "wave": "M2 12h5l3-8 4 16 3-8h5",
}


def icon(key, color=MUTED, size=20):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[key]}" stroke="{color}" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pixmap = QPixmap(size*3, size*3)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as p:
        QSvgRenderer(svg.encode()).render(p)
    pixmap.setDevicePixelRatio(3)
    return QIcon(pixmap)


class ComboBox(QComboBox):
    def __init__(self):
        super().__init__()
        self.arrow = icon("down", MUTED, 15)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            self.arrow.paint(painter, self.width() - 22, (self.height() - 15) // 2, 15, 15)


def glyph(name, tone="gray", size=18, tile=0):
    label = QLabel()
    color, bg = TONES[tone]
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setPixmap(icon(name, color, size).pixmap(QSize(size, size), label.devicePixelRatioF()))
    label.setFixedSize(tile or size, tile or size)
    if tile:
        label.setStyleSheet(f"background:{bg};border-radius:9px;")
    return label


def caption(text, role="muted"):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("role", role)
    return label


def chip(widget, text, tone):
    if widget.text() != text or widget.property("tone") != tone:
        widget.setText(text)
        widget.setProperty("tone", tone)
        color, bg = TONES[tone]
        widget.setStyleSheet(f"background:{bg};color:{color};font-weight:600;font-size:12px;"
                              "padding:4px 9px;border-radius:6px;")


def panel(pad=18, gap=10):
    widget = QFrame()
    widget.setProperty("panel", True)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return widget, layout


def action(text, slot, variant="", symbol=""):
    button = QPushButton(text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setProperty("variant", variant)
    if symbol:
        button.setIcon(icon(symbol, {"primary": "#FFFFFF", "link": BLUE}.get(variant, MUTED)))
        button.setIconSize(QSize(17, 17))
    button.clicked.connect(slot)
    return button


STATUS = {"PLANNED": "Đã lên lịch", "DUE": "Đến giờ", "EXPIRED": "Quá hạn", "MISSED": "Quá hạn",
          "CANCELLED": "Đã hủy", "ERROR": "Lỗi", "REVIEW": "Cần kiểm tra", "TESTED": "Đã thử",
          "SENT": "Đã gửi", "SENDING": "Đang gửi", "QUEUED": "Đang chờ", "READY": "Đang kiểm tra"}
