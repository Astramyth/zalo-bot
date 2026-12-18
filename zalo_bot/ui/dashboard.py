import math
from datetime import datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolTip, QVBoxLayout, QWidget,
)

from zalo_bot.schedules import VIETNAM
from zalo_bot.ui.activity_page import EventTable, LABELS
from zalo_bot.ui.design import AMBER, CORAL, MINT, MUTED, ComboBox, action, caption, chip, glyph, panel

PERIODS = {"60 phút qua": (300, 12), "24 giờ qua": (3600, 24), "7 ngày qua": (86400, 7)}
SERIES = (("SENT", MINT), ("ERROR", CORAL), ("REVIEW", AMBER))


def vn(stamp, fmt="%H:%M:%S"):
    return datetime.fromtimestamp(stamp, VIETNAM).strftime(fmt)


class DeliveryChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(100)
        self.setMouseTracking(True)
        self.samples = []
        self.setAccessibleName("Lượt gửi thật theo thời gian tiếp nhận, gồm cả lỗi và lịch quá hạn")

    def display(self, samples):
        if samples == self.samples:
            return
        self.samples = samples
        step = samples[1][0]-samples[0][0]
        self.tick_format = "%d/%m" if step == 86400 else "%H:%M"
        self.tooltips = [
            vn(t, "%d/%m  %H:%M") + " – " + vn(t+step-1, "%H:%M") + "\n" +
            "  ·  ".join(f"{LABELS[key]} {values[key]}" for key, _ in SERIES)
            for t, values in samples
        ]
        self.setAccessibleDescription("\n".join(self.tooltips))
        self.update()

    def mouseMoveEvent(self, event):
        idx = int((event.position().x()-24) / (self.width()-30) * len(self.samples))
        if 0 <= idx < len(self.samples):
            QToolTip.showText(event.globalPosition().toPoint(), self.tooltips[idx], self)

    def paintEvent(self, event):
        if not self.samples:
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            font = self.font()
            font.setPixelSize(12)
            p.setFont(font)
            h, w = self.height()-42, self.width()-30
            peak = max(sum(values.values()) for _, values in self.samples)
            if not peak:
                p.setPen(QColor(MUTED))
                p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Chưa có lượt gửi thật trong khoảng này.")
                return
            lines = 3 if h < 108 else 4
            scale = max(1, math.ceil(peak/lines))
            for i in range(lines+1):
                y = round(17+h-i*h/lines)
                p.setPen(QColor(MUTED))
                p.drawText(0, y+4, str(i*scale))
                p.setPen(QPen(QColor("#DCE3ED"), 1, Qt.PenStyle.DashLine if i else Qt.PenStyle.SolidLine))
                p.drawLine(24, y, self.width()-6, y)
            step = w/len(self.samples)
            width = min(36, step*.64)
            for i, (stamp, counts) in enumerate(self.samples):
                x = 24+step*(i+.5)
                y = 17+h
                p.setPen(Qt.PenStyle.NoPen)
                for state, color in SERIES:
                    size = h*counts[state]/(scale*lines)
                    if size:
                        p.setBrush(QColor(color))
                        p.drawRoundedRect(QRectF(x-width/2, y-size, width, size), 3, 3)
                        y -= size
                if sum(counts.values()) and y >= 15:
                    p.setPen(QColor("#1D293D"))
                    p.drawText(QRectF(x-20, y-17, 40, 16), Qt.AlignmentFlag.AlignCenter, str(sum(counts.values())))
                if i % max(1, math.ceil(49/step)) == 0:
                    p.setPen(QColor(MUTED))
                    p.drawText(QRectF(min(x-22, self.width()-44), h+22, 44, 18),
                               Qt.AlignmentFlag.AlignCenter, vn(stamp, self.tick_format))


class Dashboard(QWidget):
    def __init__(self, owner):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        metrics = QHBoxLayout()
        metrics.setSpacing(14)
        self.values = []
        for title, symbol, tone, hint in (
            ("Đã gửi", "tick", "mint", "Đã gửi đủ chữ và ảnh"),
            ("Lỗi", "cross", "red", "Gồm lịch quá hạn và yêu cầu bị chặn"),
            ("Cần kiểm tra", "alert", "amber", "Chưa xác nhận đủ chữ và ảnh. Kiểm tra nhóm trước khi gửi lại."),
            ("Lịch đang chờ", "clock", "purple", "Tất cả lịch chưa gửi, gồm cả lịch chạy thử"),
        ):
            card = QPushButton()
            card.setProperty("variant", "metric")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.clicked.connect(lambda _, i=len(self.values): owner.view_metric(i))
            card.setAccessibleName(title)
            box = QVBoxLayout(card)
            box.setContentsMargins(15, 15, 15, 15)
            box.setSpacing(5)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            card.setToolTip(hint)
            line = QHBoxLayout()
            line.addWidget(glyph(symbol, tone, 19, 32))
            line.addWidget(caption(title, "metric"), 1)
            box.addLayout(line)
            numbers = QHBoxLayout()
            value = caption("—", "number")
            self.values.append(value)
            numbers.addWidget(value)
            numbers.addStretch()
            numbers.addWidget(caption("Tất cả" if symbol == "clock" else "Hôm nay", "small"))
            box.addLayout(numbers)
            for child in card.findChildren(QLabel):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            metrics.addWidget(card, 1)
        layout.addLayout(metrics)

        mid = QHBoxLayout()
        mid.setSpacing(16)
        graph, box = panel(17, 9)
        top = QHBoxLayout()
        top.addWidget(caption("Hoạt động gửi bài", "section"), 1)
        self.period = ComboBox()
        self.period.setAccessibleName("Khoảng thời gian biểu đồ")
        self.period.addItems(PERIODS.keys())
        self.period.setCurrentIndex(1)
        self.period.currentIndexChanged.connect(lambda: owner.refresh_data())
        top.addWidget(self.period)
        box.addLayout(top)
        self.chart = DeliveryChart()
        self.chart.setToolTip("Số lượt gửi thật theo giờ tiếp nhận")
        box.addWidget(self.chart, 1)
        legend = QHBoxLayout()
        for state, color in SERIES:
            dot = QLabel()
            dot.setFixedSize(9, 9)
            dot.setStyleSheet(f"background:{color};border-radius:4px")
            legend.addWidget(dot)
            legend.addWidget(caption(LABELS[state], "small"))
            legend.addSpacing(9)
        legend.addStretch()
        box.addLayout(legend)
        mid.addWidget(graph, 5)
        card, box = panel(17, 6)
        top = QHBoxLayout()
        top.addWidget(caption("Kết nối", "section"), 1)
        top.addWidget(action("Quản lý  →", owner.open_webhook, "link"))
        box.addLayout(top)
        self.connections = []
        for title, symbol, tone in (("Zalo Web", "chat", "blue"), ("Webhook", "plug", "purple"),
                                    ("Google Sheets", "sheet", "mint")):
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(glyph(symbol, tone, 19, 34))
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(caption(title, "field"))
            hint = caption("", "small")
            hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            text.addWidget(hint)
            text.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            row.addLayout(text, 1)
            badge = caption("", "field")
            row.addWidget(badge, alignment=Qt.AlignmentFlag.AlignVCenter)
            self.connections.append((hint, badge))
            box.addLayout(row, 1)
        mid.addWidget(card, 3)
        layout.addLayout(mid, 4)

        recent, box = panel(0, 0)
        top = QHBoxLayout()
        top.setContentsMargins(18, 10, 14, 9)
        top.addWidget(caption("Lượt đăng gần đây", "section"), 1)
        top.addWidget(action("Xem nhật ký  →", owner.open_activity, "link"))
        box.addLayout(top)
        self.recent = EventTable()
        self.recent.view.activated.connect(lambda index: owner.open_activity(self.recent.model.rows[index.row()]))
        box.addWidget(self.recent, 1)
        box.addSpacing(7)
        layout.addWidget(recent, 5)

    def period_spec(self):
        return PERIODS[self.period.currentText()]

    def display(self, result):
        for label, count in zip(self.values, [result.totals[k] for k, _ in SERIES] + [result.pending]):
            label.setText(str(count))
            label.parentWidget().setAccessibleDescription(str(count))
        self.chart.display(result.series)
        self.recent.update_rows(result.recent[:20])

    def connection(self, index, detail, state, tone):
        hint, badge = self.connections[index]
        hint.setText(detail)
        hint.setToolTip(detail)
        chip(badge, state, tone)
