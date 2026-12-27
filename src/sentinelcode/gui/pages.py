"""Overview, decision editor and metadata browsers."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
    QProgressBar, QRadioButton, QSizePolicy, QVBoxLayout, QWidget,
)

from .widgets import BLUE, GREEN, RED, SLATE, TONES, Picker, Ring, button, fill, label, panel, row, table


def layout_for(page, cls):
    layout = cls(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(16)
    return layout


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def summary_line(title, text, callback):
    line = row()
    line.addWidget(label(title, "heading"))
    line.addStretch()
    line.addWidget(button(text, callback, "link"))
    return line


class Overview(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        grid = layout_for(self, QGridLayout)
        grid.setColumnStretch(0, 6)
        grid.setColumnStretch(1, 5)
        grid.setRowStretch(1, 1)
        gate, box = panel()
        grid.addWidget(gate, 0, 0)
        box.addWidget(label("Requirement gate", "heading"))
        content = row(24)
        self.ring = Ring()
        content.addWidget(self.ring)
        side = QVBoxLayout()
        side.setSpacing(6)
        self.gate = label("", "title", wrap=True)
        self.detail = label("", "muted", wrap=True)
        side.addWidget(self.gate)
        side.addWidget(self.detail)
        self.open_queue = button("Review requirements", self.review, "primary", "review")
        side.addWidget(self.open_queue, alignment=Qt.AlignLeft)
        content.addLayout(side, 1)
        box.addLayout(content)
        changes, box = panel()
        grid.addWidget(changes, 0, 1)
        self.baseline = label("", "heading")
        line = row()
        line.addWidget(self.baseline)
        line.addStretch()
        line.addWidget(button("View files  →", lambda: window.navigate(2), "link"))
        box.addLayout(line)
        self.total = label("", "big")
        box.addWidget(self.total)
        self.delta = row(3)
        box.addLayout(self.delta)
        self.legend = row(14)
        box.addLayout(self.legend)

        queue, box = panel()
        grid.addWidget(queue, 1, 0)
        box.addLayout(summary_line("Needs attention", "Full queue  →", self.review))
        self.waiting = table(["Requirement", "Status", "Previous"], [0, 132, 125])
        self.waiting.cellClicked.connect(self.open_item)
        self.waiting.cellActivated.connect(self.open_item)
        self.waiting.setCursor(Qt.PointingHandCursor)
        self.waiting.setToolTip("Open a requirement")
        box.addWidget(self.waiting, 1)
        self.empty = label("", "muted", wrap=True)
        box.addWidget(self.empty, 1)

        inventory, box = panel(margin=18, spacing=7)
        grid.addWidget(inventory, 1, 1)
        line = row()
        line.addWidget(label("Inventory", "heading"))
        line.addStretch()
        self.inventory_total = label("", "muted")
        line.addWidget(self.inventory_total)
        box.addLayout(line)
        self.languages = QVBoxLayout()
        self.languages.setSpacing(6)
        box.addLayout(self.languages, 1)
        box.addStretch()
        line = row()
        line.addWidget(label("Manifest SHA-256", "small"))
        line.addStretch()
        self.manifest = button("", self.show_manifest, "link")
        self.manifest.setAccessibleName("View full manifest digest")
        line.addWidget(self.manifest)
        box.addLayout(line)

    def show_manifest(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Snapshot identity")
        box = QVBoxLayout(dialog)
        box.setContentsMargins(20, 20, 20, 20)
        view = self.window.view
        box.addWidget(label(f"SHA-256 manifest for snapshot #{view.sid}", "heading"))
        digest = QLineEdit(view.snapshot["manifest"])
        digest.setReadOnly(True)
        digest.setMinimumWidth(digest.fontMetrics().horizontalAdvance(digest.text()) + 48)
        digest.selectAll()
        box.addWidget(digest)
        box.addWidget(button("Close", dialog.accept), alignment=Qt.AlignRight)
        dialog.exec()

    def review(self):
        if not self.window.view.requirements and not self.window.view.historical:
            self.window.add_requirements()
        else:
            self.window.navigate(1)

    def open_item(self, index, column):
        self.window.open_code(self.waiting.item(index, 0).text())

    def update_view(self, view):
        counts = view.counts
        self.ring.set_counts(counts["accepted"], len(view.requirements))
        self.gate.setText(view.gate)
        self.gate.setStyleSheet("color:" + TONES.get(view.gate, SLATE))
        outstanding = [f"{counts[k]} {k}" for k in ("pending", "inconclusive", "rejected") if counts[k]]
        self.detail.setText("  ·  ".join(outstanding) or (
            "All registered requirements accepted." if view.requirements else "No review criteria registered."))
        self.open_queue.setText("View requirements" if view.historical or not outstanding
                                else "Review requirements")
        if not view.requirements and not view.historical:
            self.open_queue.setText("Add requirements")
        current = sum(view.languages.values())
        self.baseline.setText(f"Changes since #{view.previous}" if view.previous else "Initial snapshot")
        total = sum(v for k, v in view.changes.items() if k != "Unchanged")
        self.total.setText(f"{total:,} file{'s' if total != 1 else ''} "
                           + ("changed" if view.previous else "indexed"))
        clear(self.delta)
        clear(self.legend)
        for key, color in (("Added", GREEN), ("Modified", BLUE), ("Deleted", RED)):
            count = view.changes.get(key, 0)
            if count:
                block = QFrame()
                block.setFixedHeight(10)
                block.setStyleSheet(f"background:{color}; border-radius:3px;")
                self.delta.addWidget(block, count)
            value = label(f"●  {count:,} {key.lower()}", "muted")
            value.setStyleSheet("color:" + color)
            self.legend.addWidget(value)
        if not total:
            bar = QFrame()
            bar.setFixedHeight(10)
            bar.setStyleSheet("background:#e6ebf4; border-radius:3px;")
            self.delta.addWidget(bar)
        self.legend.addStretch()
        active = [(c, s, view.prior.get(c, "—")) for c, s in view.requirements.items() if s != "accepted"]
        active.sort(key=lambda r: ["rejected", "inconclusive", "pending"].index(r[1]))
        fill(self.waiting, active[:10], (1, 2))
        self.waiting.setVisible(bool(active))
        self.empty.setVisible(not active)
        self.empty.setText("No outstanding requirements." if view.requirements
                           else "Register public requirement IDs to start a review.")
        self.inventory_total.setText(f"{current:,} files")
        digest = view.snapshot["manifest"]
        self.manifest.setText(f"{digest[:10]}…{digest[-6:]}  ↗")
        clear(self.languages)
        groups = list(view.languages.items())
        if len(groups) > 5:
            groups = groups[:4] + [("Remaining", sum(n for _, n in groups[4:]))]
        if not groups:
            self.languages.addWidget(label("No files in this snapshot.", "muted"))
        for (name, size), color in zip(groups, [BLUE, "#138375", "#8665c5", "#cc8a38", SLATE]):
            line = row()
            text = label(name)
            text.setFixedWidth(95)
            line.addWidget(text)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setRange(0, current)
            bar.setValue(size)
            bar.setAccessibleName(name)
            bar.setStyleSheet("QProgressBar {border:0; border-radius:4px; background:#edf0f6;}"
                              "QProgressBar::chunk {border-radius:4px; background:" + color + ";}")
            line.addWidget(bar, 1)
            amount = label(f"{size:,}")
            amount.setFixedWidth(60)
            amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            line.addWidget(amount)
            self.languages.addLayout(line)


class Queue(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = layout_for(self, QHBoxLayout)
        left, box = panel()
        layout.addWidget(left, 6)
        top = row()
        self.title = label("Requirements", "heading")
        top.addWidget(self.title)
        top.addStretch()
        self.add = button("Add requirements", window.add_requirements, symbol="plus")
        top.addWidget(self.add)
        box.addLayout(top)
        line = row()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find requirement")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.filters = Picker()
        self.filters.setAccessibleName("Filter requirements")
        self.filters.addItems(["All statuses", "Outstanding", "Pending", "Inconclusive", "Rejected", "Accepted"])
        self.filters.currentIndexChanged.connect(self.filter)
        line.addWidget(self.search, 1)
        line.addWidget(self.filters)
        box.addLayout(line)
        self.grid = table(["Requirement", "Status", "Previous"], [0, 128, 120])
        self.grid.currentCellChanged.connect(self.select)
        box.addWidget(self.grid, 1)
        right, box = panel()
        layout.addWidget(right, 5)
        self.code = label("", "heading", wrap=True)
        self.code.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.current = label("", "muted", wrap=True)
        box.addWidget(self.code)
        box.addWidget(self.current)
        self.help = label("Use the supporting evidence held in your team's register.", "muted", wrap=True)
        box.addWidget(self.help)
        self.options = QButtonGroup(self)
        self.choices = {}
        for status, text in [("accepted", "Accept  ·  Evidence confirmed"),
                             ("rejected", "Reject  ·  Evidence conflicts"),
                             ("inconclusive", "Inconclusive  ·  Evidence missing")]:
            choice = QRadioButton(text)
            self.options.addButton(choice)
            self.choices[status] = choice
            box.addWidget(choice)
        self.options.buttonClicked.connect(self.check)
        self.recent = label("", "muted", wrap=True)
        box.addWidget(self.recent)
        box.addStretch()
        self.note = label("", "muted", wrap=True)
        box.addWidget(self.note)
        self.save = button("Record decision", self.record, "primary", "check")
        self.next = button("Next pending", self.advance, symbol="arrow")
        actions = row()
        actions.addWidget(self.save)
        actions.addWidget(self.next)
        box.addLayout(actions)

    def update_view(self, view, focus=None, reset=False):
        self.add.setVisible(not view.historical)
        if reset or focus:
            self.search.clear()
            self.filters.setCurrentIndex(0)
        self.title.setText(f"Requirements  ·  {len(view.requirements)}")
        self.populate(focus)

    def filter(self, *args):
        if self.window.view:
            self.populate()

    def populate(self, focus=None):
        view = self.window.view
        query = self.search.text().casefold()
        status = self.filters.currentText().lower()
        values = [(c, s, view.prior.get(c, "—")) for c, s in view.requirements.items()
                  if query in c.casefold() and (status == "all statuses" or s == status or
                                                (status == "outstanding" and s != "accepted"))]
        self.grid.blockSignals(True)
        fill(self.grid, values, (1, 2))
        self.grid.blockSignals(False)
        index = next((i for i, v in enumerate(values) if v[0] == focus), None)
        if index is None:
            index = next((i for i, v in enumerate(values) if v[1] != "accepted"), 0)
        if values:
            self.grid.setCurrentCell(index, 0)
        self.select(index if values else -1)

    def select(self, index, *args):
        view = self.window.view
        code = self.grid.item(index, 0).text() if index >= 0 else ""
        self.selected_code = code
        self.code.setToolTip(code)
        self.code.setText(self.code.fontMetrics().elidedText(code, Qt.ElideMiddle, 325)
                          if code else "No matching requirements")
        self.current.setText(f"Snapshot #{view.sid}  ·  {view.requirements[code].capitalize()}" if code else "")
        recent = next((e for e in view.history if e["code"] == code), None)
        self.recent.setText("Last decision   " + recent["created"] + " UTC" if recent else "")
        self.note.clear()
        editable = bool(code) and not view.historical
        self.help.setVisible(editable)
        self.options.setExclusive(False)
        for status, choice in self.choices.items():
            choice.setChecked(bool(code) and status == view.requirements[code])
            choice.setEnabled(editable)
            choice.setVisible(bool(code))
        self.options.setExclusive(True)
        self.save.setEnabled(False)
        self.save.setVisible(not view.historical)
        self.next.setEnabled(any(c != code and s == "pending" for c, s in view.requirements.items()))

    def check(self, *args):
        self.save.setEnabled(not self.window.view.historical and
                             self.chosen() != self.window.view.requirements.get(self.selected_code))

    def chosen(self):
        return next((s for s, b in self.choices.items() if b.isChecked()), None)

    def record(self):
        self.window.record(self.selected_code, self.chosen())

    def advance(self):
        items = list(self.window.view.requirements.items())
        start = next((i + 1 for i, pair in enumerate(items) if pair[0] == self.selected_code), 0)
        for code, status in items[start:] + items[:start]:
            if status == "pending":
                self.window.open_code(code)
                break


def size_text(value):
    if value is None:
        return "—"
    if value < 1024:
        return f"{value} B"
    return f"{value / 1024:,.1f} KiB"


class Files(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = layout_for(self, QVBoxLayout)
        frame, box = panel()
        layout.addWidget(frame)
        line = row()
        self.heading = label("", "heading")
        line.addWidget(self.heading, 1)
        self.mode = Picker()
        self.mode.setAccessibleName("File list mode")
        self.mode.addItems(["Changes", "Current files", "Added", "Modified", "Deleted"])
        self.mode.activated.connect(lambda: self.load())
        line.addWidget(self.mode)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Relative path")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(lambda: self.load())
        line.addWidget(self.search)
        line.addWidget(button("Search", lambda: self.load()))
        box.addLayout(line)
        self.grid = table(["Path", "Change", "Language", "Before", "After"], [0, 120, 130, 124, 124])
        box.addWidget(self.grid)
        footer = row()
        self.info = label("", "muted")
        footer.addWidget(self.info)
        footer.addStretch()
        self.back = button("Previous", lambda: self.load(self.offset - 100))
        self.more = button("Next", lambda: self.load(self.offset + 100))
        footer.addWidget(self.back)
        footer.addWidget(self.more)
        box.addLayout(footer)

    def load(self, offset=0):
        view = self.window.view
        self.heading.setText(f"Snapshot #{view.previous} → #{view.sid}" if view.previous else "Initial inventory")
        mode, query = self.mode.currentText(), self.search.text()
        if (mode, query) != getattr(self, "criteria", None):
            offset = 0
        self.criteria = mode, query
        self.offset = offset
        self.grid.setRowCount(0)
        self.back.setEnabled(False)
        self.more.setEnabled(False)
        self.info.clear()
        self.window.run("Reading inventory", lambda: self.window.store.files(view, mode, query, offset),
                        self.display)

    def display(self, result):
        records, more = result
        fill(self.grid, [(r["path"], r["change"], r["language"], size_text(r["old_size"]),
                          size_text(r["size"])) for r in records], (1,))
        self.back.setEnabled(self.offset > 0)
        self.more.setEnabled(more)
        self.info.setText(f"Files {self.offset+1}–{self.offset+len(records)}" if records else "No matching files")


class History(QWidget):
    def __init__(self, window):
        super().__init__()
        layout = layout_for(self, QVBoxLayout)
        frame, box = panel()
        layout.addWidget(frame)
        self.title = label("", "heading")
        box.addWidget(self.title)
        self.grid = table(["Event", "Recorded (UTC)", "Requirement", "Decision", "Reason"],
                          [78, 193, 0, 130, 210])
        box.addWidget(self.grid, 1)
        self.grid.cellDoubleClicked.connect(lambda i, _: window.open_code(self.grid.item(i, 2).text()))
        footer = row()
        self.note = label("", "muted")
        footer.addWidget(self.note)
        footer.addStretch()
        self.back = button("Previous", lambda: self.show_page(self.offset - 100))
        self.next = button("Next", lambda: self.show_page(self.offset + 100))
        footer.addWidget(self.back)
        footer.addWidget(self.next)
        box.addLayout(footer)

    def update_view(self, view):
        self.title.setText(f"Decisions for snapshot #{view.sid}")
        self.records = view.history
        self.show_page(0)

    def show_page(self, offset):
        self.offset = offset
        page = self.records[offset:offset+100]
        self.back.setEnabled(offset > 0)
        self.next.setEnabled(offset + 100 < len(self.records))
        fill(self.grid, [(str(e["id"]), e["created"], e["code"], e["status"], e["reason"])
                         for e in page], (3,))
        self.note.setText(f"{offset+1}–{offset+len(page)} of {len(self.records)}  ·  "
                          "Double-click to open a requirement." if page else
                          "No decisions recorded for this snapshot.")
