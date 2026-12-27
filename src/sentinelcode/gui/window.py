"""Desktop shell. Only the main thread touches widgets."""
from functools import partial
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Slot
from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QLineEdit, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import handoff
from ..ledger import IDENTIFIER
from .pages import Files, History, Overview, Queue
from .widgets import BLUE, SLATE, STYLE, Picker, button, icon, label, panel, row


class Task(QThread):
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
        self.failed = False

    def run(self):
        try:
            self.result = self.operation()
        except Exception:
            # The operator gets a fixed explanation. Never render paths or exception text.
            self.failed = True


class NewProject(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("New project")
        self.setMinimumWidth(570)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(14)
        box.addWidget(label("Register a local project", "heading"))
        self.name = QLineEdit()
        self.name.setPlaceholderText("Public project ID, e.g. atlas-docs")
        self.name.setMaxLength(64)
        box.addWidget(self.name)
        line = row()
        self.path = QLineEdit()
        self.path.setPlaceholderText("Absolute path to a frozen local folder")
        line.addWidget(self.path, 1)
        line.addWidget(button("Browse…", self.choose))
        box.addLayout(line)
        box.addWidget(label(
            "The first snapshot reads all files, including ignored and untracked files. "
            "Only .git is excluded. Use a stable export with no links. Paths, sizes and "
            "hashes stay in private storage.", "muted", wrap=True))
        self.confirm = QCheckBox("I have permission to inventory this entire folder.")
        box.addWidget(self.confirm)
        actions = row()
        actions.addStretch()
        actions.addWidget(button("Cancel", self.reject))
        self.create = button("Create and snapshot", self.accept, "primary")
        actions.addWidget(self.create)
        box.addLayout(actions)
        self.name.textChanged.connect(self.validate)
        self.path.textChanged.connect(self.validate)
        self.confirm.toggled.connect(self.validate)
        self.validate()

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Select project", "",
                                                QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
        if path:
            self.path.setText(path)

    def validate(self, *args):
        path = Path(self.path.text())
        self.create.setEnabled(bool(IDENTIFIER.fullmatch(self.name.text()) and path.is_absolute()
                                    and ".." not in path.parts and self.confirm.isChecked()))


class AddRequirements(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add requirements")
        self.setMinimumWidth(465)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(14)
        box.addWidget(label("Register public requirement IDs", "heading"))
        box.addWidget(label("One ID per line. Start with a letter and use up to 64 letters, digits, "
                            "hyphens or underscores. Keep evidence in your separate register.",
                            "muted", wrap=True))
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Release-policy\nAccess-review")
        box.addWidget(self.editor)
        self.message = label("", "muted")
        box.addWidget(self.message)
        line = row()
        line.addStretch()
        line.addWidget(button("Cancel", self.reject))
        self.save = button("Add requirements", self.accept, "primary")
        line.addWidget(self.save)
        box.addLayout(line)
        self.editor.textChanged.connect(self.validate)
        self.validate()

    def validate(self):
        self.codes = [s.strip() for s in self.editor.toPlainText().splitlines() if s.strip()]
        duplicate = len(set(self.codes)) != len(self.codes) or any(
            c in self.parent().view.requirements for c in self.codes)
        valid = all(IDENTIFIER.fullmatch(c) for c in self.codes)
        self.message.setText("Remove duplicate or existing IDs." if duplicate else
                             "Check the ID format." if not valid else "")
        self.save.setEnabled(bool(self.codes and valid and not duplicate))


HINTS = {
    "Opening workspace": "Check private directory permissions. For an older store, back it up and run CLI init.",
    "Registering project": "Use a unique project ID and a non-overlapping frozen directory. "
                           "Check access, links and inventory limits. No project was added.",
    "Creating snapshot": "Check that the registered folder is unchanged, accessible and within the "
                         "inventory limits. No partial snapshot was saved.",
    "Saving decision": "Refresh the project and check that this is the latest snapshot.",
    "Adding requirements": "Refresh the project and check that each public ID is new.",
    "Exporting review": "Check private storage and free disk space. Discard any incomplete export.",
}


class Window(QMainWindow):
    def __init__(self, store, demo=False):
        super().__init__()
        self.store = store
        self.demo = demo
        self.view = None
        self.task = None
        self.setWindowTitle("SentinelCode AI" + ("  ·  Demo" if demo else ""))
        self.setWindowIcon(icon("logo", BLUE))
        self.resize(1160, 795)
        self.setMinimumSize(940, 680)
        palette = self.palette()
        for role, color in [(QPalette.Window, "#f4f6fb"), (QPalette.WindowText, "#1b2840"),
                            (QPalette.Base, "white"), (QPalette.Text, "#1b2840"),
                            (QPalette.Button, "white"), (QPalette.ButtonText, "#1b2840"),
                            (QPalette.Highlight, BLUE), (QPalette.PlaceholderText, SLATE)]:
            palette.setColor(role, QColor(color))
        self.setPalette(palette)
        self.setStyleSheet(STYLE)
        self.root = QWidget()
        self.root.setObjectName("root")
        self.setCentralWidget(self.root)
        shell = QVBoxLayout(self.root)
        shell.setSpacing(0)
        shell.setContentsMargins(0, 0, 0, 0)
        bar, top = panel("bar", 0)
        line = row(13)
        line.setContentsMargins(25, 15, 25, 15)
        logo = label()
        logo.setPixmap(icon("logo", BLUE).pixmap(30, 30))
        line.addWidget(logo)
        line.addWidget(label("SentinelCode AI", "brand"))
        line.addSpacing(12)
        self.projects = Picker()
        self.projects.setAccessibleName("Project")
        self.projects.setFixedWidth(174)
        self.projects.activated.connect(self.switch_project)
        line.addWidget(self.projects)
        self.new = button("Project", self.new_project, symbol="plus")
        self.new.setVisible(not demo)
        line.addWidget(self.new)
        line.addStretch()
        line.addWidget(label("Demo · temporary" if demo else "Local workspace", "tag"))
        self.snapshots = Picker()
        self.snapshots.setAccessibleName("Snapshot")
        self.snapshots.setFixedWidth(214)
        self.snapshots.activated.connect(self.switch_snapshot)
        line.addWidget(self.snapshots)
        self.refresh = button("", self.reload, symbol="refresh")
        self.refresh.setToolTip("Reload the latest snapshot")
        self.refresh.setAccessibleName("Reload latest")
        line.addWidget(self.refresh)
        top.addLayout(line)
        shell.addWidget(bar)

        self.nav, box = panel("tabs", 0)
        line = row(12)
        line.setContentsMargins(19, 0, 25, 0)
        self.tabs = []
        self.tab_info = [("Overview", "overview"), ("Review queue", "review"),
                         ("Files", "files"), ("Decision history", "history")]
        for i, (text, symbol) in enumerate(self.tab_info):
            tab = button(text, lambda checked=False, n=i: self.navigate(n), "tab", symbol)
            tab.setCheckable(True)
            self.tabs.append(tab)
            line.addWidget(tab)
        line.addStretch()
        self.readonly = label("Historical · Read only", "notice")
        line.addWidget(self.readonly, alignment=Qt.AlignVCenter)
        box.addLayout(line)
        shell.addWidget(self.nav)

        body, content = panel("bare", 25, 18)
        shell.addWidget(body, 1)
        self.heading = row()
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self.title = label("", "title")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.subtitle = label("", "muted")
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        self.heading.addLayout(titles, 1)
        self.export = button("Export review", self.export_review, symbol="export")
        self.capture = button("New snapshot", self.create_snapshot, "primary", "layers")
        self.heading.addWidget(self.export)
        self.heading.addWidget(self.capture)
        content.addLayout(self.heading)
        self.pages = QStackedWidget()
        self.overview = Overview(self)
        self.queue = Queue(self)
        self.files = Files(self)
        self.history = History(self)
        empty, empty_layout = panel()
        empty_layout.addStretch()
        self.welcome = label("", "title")
        self.explain = label("", "muted")
        self.start = button("New project", self.first_step, "primary", "plus")
        for widget in (self.welcome, self.explain, self.start):
            empty_layout.addWidget(widget, alignment=Qt.AlignHCenter)
        empty_layout.addStretch()
        for page in [self.overview, self.queue, self.files, self.history, empty]:
            self.pages.addWidget(page)
        content.addWidget(self.pages, 1)
        footer = row()
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedSize(100, 8)
        self.progress.hide()
        footer.addWidget(self.progress)
        self.message = label("", "small")
        footer.addWidget(self.message)
        footer.addStretch()
        footer.addWidget(label("Human decisions only  ·  No automated security verdict", "small"))
        content.addLayout(footer)
        self.nav.hide()
        self.pages.setCurrentIndex(4)
        self.run("Opening workspace", store.start, self.display)

    def run(self, description, operation, callback):
        if self.task:
            return
        self.root.setEnabled(False)
        self.progress.show()
        self.message.setText(description + "…")
        self.job = description
        self.callback = callback
        self.task = Task(operation)
        self.task.finished.connect(self.complete)
        self.task.start()

    @Slot()
    def complete(self):
        task, callback = self.task, self.callback
        self.task = self.callback = None
        self.progress.hide()
        self.root.setEnabled(True)
        task.deleteLater()
        if task.failed:
            self.message.setText("Operation failed")
            if self.view:
                self.sync_pickers()
            QMessageBox.warning(self, self.job + " failed", HINTS.get(self.job, "Check the private store and refresh."))
            if self.view is None:
                self.close()
            return
        self.message.setText("Demo data is cleared on exit." if self.demo else "Local store")
        callback(task.result)

    def closeEvent(self, event):
        if self.task:
            self.message.setText("Waiting for the current operation. Close again when it finishes.")
            event.ignore()
        else:
            super().closeEvent(event)

    def sync_pickers(self):
        view = self.view
        self.projects.clear()
        self.projects.addItems(view.projects)
        self.projects.setCurrentText(view.name or "")
        self.projects.setVisible(bool(view.projects))
        self.projects.setToolTip(view.name or "")
        self.snapshots.clear()
        for i, snap in enumerate(view.snapshots):
            title = f"Snapshot #{snap['id']}" + (" · Latest" if not i else "")
            self.snapshots.addItem(icon("layers"), title, snap["id"])
        self.snapshots.setCurrentIndex(self.snapshots.findData(view.sid))
        self.snapshots.setToolTip(self.snapshots.currentText())
        self.snapshots.setVisible(bool(view.snapshot))

    def display(self, view, page=0, focus=None, note=None):
        reset = not self.view or (self.view.name, self.view.sid) != (view.name, view.sid)
        self.view = view
        self.sync_pickers()
        self.nav.setVisible(bool(view.sid))
        self.readonly.setVisible(view.historical)
        self.capture.setVisible(bool(view.sid) and not view.historical)
        self.export.setVisible(bool(view.sid))
        self.title.setText(self.title.fontMetrics().elidedText(view.name or "", Qt.ElideMiddle, 480))
        self.title.setToolTip(view.name or "")
        self.subtitle.setText("")
        if not view.sid:
            self.pages.setCurrentIndex(4)
            self.welcome.setText("Create the first snapshot" if view.name else "Start a project review")
            self.explain.setText("Capture the registered folder to begin reviewing requirements."
                                 if view.name else "Register an authorized folder to compare snapshots and track decisions.")
            self.start.setText("New snapshot" if view.name else "New project")
            return
        self.subtitle.setText(f"Snapshot #{view.sid}    /    {view.snapshot['created']} UTC")
        self.overview.update_view(view)
        self.queue.update_view(view, focus, reset)
        self.history.update_view(view)
        if reset:
            self.files.search.clear()
            self.files.mode.setCurrentIndex(0)
        if note:
            self.queue.note.setText(note)
        self.navigate(page)

    def navigate(self, index):
        for i, tab in enumerate(self.tabs):
            tab.setChecked(i == index)
            tab.setIcon(icon(self.tab_info[i][1], BLUE if i == index else SLATE))
        self.pages.setCurrentIndex(index)
        if index == 2:
            self.files.load()

    def open_code(self, code):
        self.queue.update_view(self.view, code)
        self.navigate(1)

    def first_step(self):
        if self.view.name:
            self.create_snapshot()
        else:
            self.new_project()

    def new_project(self):
        dialog = NewProject(self)
        if dialog.exec():
            create = partial(self.store.create, dialog.name.text(), dialog.path.text(),
                             authorized=dialog.confirm.isChecked())
            self.run("Registering project", create, self.display)

    def create_snapshot(self):
        prompt = ("Inventory the registered folder again? Ensure it is frozen and still authorized. "
                  "The new snapshot starts with all requirements pending.")
        if QMessageBox.question(self, "Create snapshot", prompt,
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Yes:
            self.run("Creating snapshot", partial(self.store.snapshot, self.view.name), self.display)

    def add_requirements(self):
        dialog = AddRequirements(self)
        if dialog.exec():
            action = partial(self.store.add, self.view.name, self.view.sid, dialog.codes)
            self.run("Adding requirements", action, partial(self.display, page=1, focus=dialog.codes[0]))

    def record(self, code, status):
        action = partial(self.store.record, self.view.name, self.view.sid, code, status)
        self.run("Saving decision", action, partial(self.display, page=1, focus=code,
                                                   note="Decision saved to this snapshot."))

    def reload(self):
        self.run("Loading project", partial(self.store.load, self.view.name), self.display)

    def switch_project(self, index):
        self.run("Loading project", partial(self.store.load, self.projects.itemText(index)), self.display)

    def switch_snapshot(self, index):
        op = partial(self.store.load, self.view.name, self.snapshots.itemData(index))
        self.run("Loading snapshot", op, partial(self.display, page=self.pages.currentIndex()))

    def export_review(self):
        action = partial(handoff.export, self.store, self.view.name, self.view.sid)
        self.run("Exporting review", action, self.exported)

    def exported(self, output):
        box = QMessageBox(self)
        box.setWindowTitle("Review exported")
        box.setTextFormat(Qt.PlainText)
        box.setText("Saved review.html and review.json")
        box.setInformativeText(f"{output}\n\nKeep these files private." +
                               (" Demo exports are removed on exit." if self.demo else ""))
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.exec()
