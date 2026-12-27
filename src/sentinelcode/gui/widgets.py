"""Small, native widgets shared by the desktop views."""
from html import escape

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

BLUE = "#4159cc"
GREEN = "#087d65"
AMBER = "#a55d0c"
RED = "#bc3e55"
SLATE = "#596984"
TONES = {"accepted": GREEN, "pending": SLATE, "inconclusive": AMBER, "rejected": RED,
         "Added": GREEN, "Modified": BLUE, "Deleted": RED, "Unchanged": SLATE,
         "All accepted": GREEN, "Needs review": AMBER, "Changes requested": RED}

PATHS = {
    "overview": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "review": "M2 6l2 2 4-5m3 3h10M2 17l2 2 4-5m3 3h10",
    "files": "M3 4h7l2 3h9v13H3z M3 10h18",
    "history": "M3 4v6h6M3 10a9 9 0 1 1 1 7M12 6v6l4 2",
    "refresh": "M21 4v6h-6M3 20v-6h6M21 10a9 9 0 0 0-17-3M3 14a9 9 0 0 0 17 3",
    "export": "M12 2v13m-5-5 5 5 5-5M4 15v6h16v-6",
    "plus": "M12 4v16m-8-8h16",
    "arrow": "M4 12h16m-6-6 6 6-6 6",
    "layers": "M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5",
    "check": "M3 12l6 6L21 5",
    "down": "M6 9l6 6 6-6",
    "logo": "M12 0 23 6 17.5 9 12 6 6.5 9 17.5 15 12 18 1 12V6z"
            " M12 24 1 18 6.5 15 12 18 17.5 15 6.5 9 12 6 23 12V18z",
}


def icon(name, color=SLATE):
    paint = (f'fill="{color}" fill-rule="nonzero"' if name == "logo"
             else f'fill="none" stroke="{color}" stroke-width="1.8"')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[name]}" {paint} stroke-linecap="round" stroke-linejoin="round"/></svg>')
    image = QPixmap(72, 72)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return QIcon(image)


class Picker(QComboBox):
    """Give styled combo boxes a visible arrow on Qt platform themes."""
    def __init__(self):
        super().__init__()
        self.arrow = icon("down")
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        self.arrow.paint(painter, self.width() - 26, (self.height() - 16) // 2, 16, 16)
        painter.end()


def label(text="", style="", *, wrap=False):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(text)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, style="", symbol=None):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.PointingHandCursor)
    if symbol:
        color = "#ffffff" if style == "primary" else BLUE if style == "link" else SLATE
        widget.setIcon(icon(symbol, color))
        widget.setIconSize(QSize(17, 17))
    widget.clicked.connect(callback)
    return widget


def row(spacing=10):
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    return layout


def panel(style="card", margin=21, spacing=12):
    frame = QFrame()
    frame.setObjectName(style)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
    return frame, layout


def table(headers, widths):
    grid = QTableWidget(0, len(headers))
    grid.setHorizontalHeaderLabels(headers)
    grid.verticalHeader().hide()
    grid.verticalHeader().setDefaultSectionSize(38)
    grid.setShowGrid(False)
    grid.setWordWrap(False)
    grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
    grid.setSelectionBehavior(QAbstractItemView.SelectRows)
    grid.setSelectionMode(QAbstractItemView.SingleSelection)
    grid.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    head = grid.horizontalHeader()
    head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    head.setHighlightSections(False)
    for i, width in enumerate(widths):
        if width:
            grid.setColumnWidth(i, width)
        else:
            head.setSectionResizeMode(i, QHeaderView.Stretch)
    return grid


def fill(grid, values, tones=()):
    grid.setRowCount(0)
    grid.setRowCount(len(values))
    for i, cells in enumerate(values):
        for j, value in enumerate(cells):
            display = value.capitalize() if j in tones and value in TONES else value
            item = QTableWidgetItem(display)
            item.setToolTip("<span>" + escape(display) + "</span>")
            if j in tones and value in TONES:
                item.setForeground(QColor(TONES[value]))
            grid.setItem(i, j, item)


class Ring(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(114, 114)
        self.value = self.total = 0

    def set_counts(self, value, total):
        self.value, self.total = value, total
        self.setAccessibleName(f"{value} of {total} requirements accepted")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(7, 7, 100, 100)
        painter.setPen(QPen(QColor("#e9edf6"), 10))
        painter.drawEllipse(rect)
        if self.total:
            arc = QPen(QColor(GREEN if self.value == self.total else BLUE), 10)
            arc.setCapStyle(Qt.RoundCap)
            painter.setPen(arc)
            painter.drawArc(rect, 90 * 16, round(-5760 * self.value / self.total))
        font = painter.font()
        font.setPixelSize(23 if self.total < 100 else 17)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#192841"))
        painter.drawText(0, 32, 114, 31, Qt.AlignCenter, f"{self.value}/{self.total}")
        font.setBold(False)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(SLATE))
        painter.drawText(0, 62, 114, 20, Qt.AlignCenter, "accepted")
        painter.end()


STYLE = """
QWidget { font-family:Lato,"Noto Sans",sans-serif; font-size:15px; color:#1b2840; }
QMainWindow, QDialog, QWidget#root {background:#f4f6fb;}
QFrame#bar, QFrame#tabs {background:white; border-bottom:1px solid #dfe4ee;}
QFrame#card {background:white; border-radius:13px; border:1px solid #dfe5ee;}
QFrame#bare, QLabel {background:transparent; border:none;}
QLabel#title {font-size:25px; font-weight:700;}
QLabel#brand {font-size:19px; font-weight:700;}
QLabel#heading {font-size:17px; font-weight:650;}
QLabel#big {font-size:29px; font-weight:700;}
QLabel#muted {color:#596984; font-size:14px;}
QLabel#small {color:#596984; font-size:13px;}
QLabel#tag {background:#edf0ff; color:#354bbb; padding:5px 10px; border-radius:6px; font-size:12px;}
QLabel#notice {background:#fff0d8; color:#844706; padding:6px 10px; border-radius:6px;}
QPushButton, QComboBox, QLineEdit, QPlainTextEdit {
  background:white; border:1px solid #ced6e4; border-radius:7px;
  min-height:22px; padding:6px 11px; selection-background-color:#405ad2;
}
QPushButton {font-weight:550;}
QPushButton:hover, QComboBox:hover {background:#f3f5ff; border-color:#a3b0e7;}
QPushButton:pressed {background:#e2e7fd;}
QPushButton#primary {background:#4059cf; color:white; border:1px solid #4059cf;}
QPushButton#primary:hover {background:#3349bb;}
QPushButton#primary:disabled {background:#d8dff7; color:#58678e; border-color:#d8dff7;}
QPushButton#link {background:transparent; color:#3951c7; border:none; padding:3px 1px;}
QPushButton#link:hover {color:#172e9b; text-decoration:underline;}
QPushButton#tab {border:0; border-bottom:3px solid transparent;
  color:#51607a; padding:12px 10px; border-radius:0;}
QPushButton#tab:checked {color:#334dc7; border-bottom:3px solid #4059cf;}
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {border-color:#4059cf;}
QPushButton:disabled, QComboBox:disabled {color:#77859b; background:#f3f5f9;}
QComboBox {padding-right:4px; font-size:14px;}
QComboBox::drop-down {width:23px; border:0;}
QComboBox::down-arrow {width:0px; height:0px;}
QAbstractItemView {background:white; selection-color:#243a91; selection-background-color:#e8edff;}
QTableWidget {border:none; gridline-color:transparent;}
QTableWidget::item {border:0; border-bottom:1px solid #eef1f6; padding:0 9px;}
QTableWidget::item:selected {color:#243a91; background:#e8edff;}
QHeaderView::section {background:#f4f6fa; color:#52637d; border:none;
  padding:9px; font-size:13px; font-weight:600;}
QRadioButton {padding:10px; border:1px solid #d8deea; border-radius:7px; spacing:9px;}
QRadioButton:checked {background:#edf1ff; border-color:#6377dd;}
QRadioButton:hover {border-color:#6377dd;}
QCheckBox {spacing:8px;}
QToolTip {color:#1b2840; background:white; border:1px solid #d8deea;}
"""
