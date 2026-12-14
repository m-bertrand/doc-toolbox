import ctypes
import os
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent, QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from tools import TOOLS

APP_NAME = os.environ.get("DOCTOOLBOX_NAME", "Doc Toolbox")
ICON_PATH = Path(__file__).parent / "AppIcon.icns"


def set_macos_app_name(name: str):
    if sys.platform != "darwin":
        return
    try:
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Foundation")

        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]

        msg0 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        msg1_str = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(("objc_msgSend", objc))
        msg1_bool = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        msg2_void = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))

        NSBundle = objc.objc_getClass(b"NSBundle")
        NSString = objc.objc_getClass(b"NSString")
        bundle = msg0(NSBundle, objc.sel_registerName(b"mainBundle"))
        info = msg0(bundle, objc.sel_registerName(b"infoDictionary"))
        if info:
            sel_set = objc.sel_registerName(b"setObject:forKey:")
            if msg1_bool(info, objc.sel_registerName(b"respondsToSelector:"), sel_set):
                ns_name = msg1_str(NSString, objc.sel_registerName(b"stringWithUTF8String:"), name.encode("utf-8"))
                for key in (b"CFBundleName", b"CFBundleDisplayName"):
                    ns_key = msg1_str(NSString, objc.sel_registerName(b"stringWithUTF8String:"), key)
                    msg2_void(info, sel_set, ns_name, ns_key)
    except Exception:
        pass


class FileDropList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setAlternatingRowColors(True)
        self.setMinimumHeight(130)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.source() == self:
            super().dragEnterEvent(event)
        elif event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.source() == self:
            super().dragMoveEvent(event)
        elif event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        if event.source() == self:
            super().dropEvent(event)
        elif event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                local = url.toLocalFile()
                if local and Path(local).is_file():
                    self.add_unique_file(local)
            event.acceptProposedAction()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.remove_selected()
        else:
            super().keyPressEvent(event)

    def add_unique_file(self, path: str):
        existing = [self.item(i).text() for i in range(self.count())]
        if path not in existing:
            self.addItem(path)

    def remove_selected(self):
        for item in self.selectedItems():
            self.takeItem(self.row(item))

    def move_selected(self, delta: int):
        row = self.currentRow()
        if row < 0:
            return
        target = row + delta
        if 0 <= target < self.count():
            item = self.takeItem(row)
            self.insertItem(target, item)
            self.setCurrentRow(target)


class WorkerThread(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(str)

    def __init__(self, runner, files: list[str], options: dict, mode: str = "per_file"):
        super().__init__()
        self.runner = runner
        self.files = files
        self.options = options
        self.mode = mode

    def run(self):
        last_folder = ""
        if self.mode == "batch":
            try:
                folder = self.runner(self.files, self.options, self.log_signal.emit)
                if folder:
                    last_folder = str(folder)
            except Exception as exc:
                self.log_signal.emit(f"Erreur : {exc}")
        else:
            for f in self.files:
                try:
                    folder = self.runner(f, self.options, self.log_signal.emit)
                    if folder:
                        last_folder = str(folder)
                except Exception as exc:
                    self.log_signal.emit(f"Erreur sur {Path(f).name} : {exc}")
        self.finished_signal.emit(last_folder)


class ToolboxWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(840, 600)
        self.current_tool = TOOLS[0]
        self.option_widgets: dict = {}
        self.last_output_folder = ""
        self.worker: WorkerThread | None = None

        self._build_ui()
        self.tool_list.setCurrentRow(0)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(14)

        self.tool_list = QListWidget()
        self.tool_list.setFixedWidth(220)
        for tool in TOOLS:
            self.tool_list.addItem(tool["name"])
        self.tool_list.currentRowChanged.connect(self._on_tool_changed)
        root.addWidget(self.tool_list)

        right = QVBoxLayout()
        right.setSpacing(10)
        root.addLayout(right, 1)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-size: 18px; font-weight: 600;")
        right.addWidget(self.title_label)

        self.desc_label = QLabel()
        self.desc_label.setWordWrap(True)
        self.desc_label.setStyleSheet("color: #666;")
        right.addWidget(self.desc_label)

        drop_hint = QLabel("Glisse-dépose tes fichiers ci-dessous (tu peux aussi les réordonner à la souris) :")
        right.addWidget(drop_hint)

        self.file_list = FileDropList()
        right.addWidget(self.file_list)

        file_btns = QHBoxLayout()
        btn_add = QPushButton("Ajouter...")
        btn_add.clicked.connect(self._browse_files)
        btn_up = QPushButton("Monter")
        btn_up.clicked.connect(lambda: self.file_list.move_selected(-1))
        btn_down = QPushButton("Descendre")
        btn_down.clicked.connect(lambda: self.file_list.move_selected(1))
        btn_remove = QPushButton("Retirer")
        btn_remove.clicked.connect(self.file_list.remove_selected)
        btn_clear = QPushButton("Tout vider")
        btn_clear.clicked.connect(self.file_list.clear)

        for btn in (btn_add, btn_up, btn_down, btn_remove, btn_clear):
            file_btns.addWidget(btn)
        file_btns.addStretch()
        right.addLayout(file_btns)

        options_frame = QFrame()
        options_frame.setFrameShape(QFrame.Shape.StyledPanel)
        self.options_layout = QFormLayout(options_frame)
        self.options_layout.setContentsMargins(10, 10, 10, 10)
        right.addWidget(options_frame)

        action_row = QHBoxLayout()
        self.run_btn = QPushButton("Exécuter")
        self.run_btn.setMinimumHeight(34)
        self.run_btn.clicked.connect(self._run_tool)

        self.open_folder_btn = QPushButton("Ouvrir le dossier")
        self.open_folder_btn.setEnabled(False)
        self.open_folder_btn.clicked.connect(self._open_last_folder)

        action_row.addWidget(self.run_btn, 1)
        action_row.addWidget(self.open_folder_btn)
        right.addLayout(action_row)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("Le journal d'exécution apparaîtra ici...")
        self.log_box.setMinimumHeight(110)
        right.addWidget(self.log_box)

    def _on_tool_changed(self, row: int):
        if row < 0 or row >= len(TOOLS):
            return
        self.current_tool = TOOLS[row]
        self.title_label.setText(self.current_tool["name"])
        self.desc_label.setText(self.current_tool["description"])

        while self.options_layout.rowCount():
            self.options_layout.removeRow(0)
        self.option_widgets.clear()

        for opt in self.current_tool.get("options", []):
            kind = opt["type"]
            if kind == "int":
                widget = QSpinBox()
                widget.setRange(opt.get("min", 0), opt.get("max", 10000))
                widget.setValue(opt["default"])
                self.options_layout.addRow(opt["label"] + " :", widget)
                self.option_widgets[opt["key"]] = widget
            elif kind == "bool":
                widget = QCheckBox(opt["label"])
                widget.setChecked(opt["default"])
                self.options_layout.addRow(widget)
                self.option_widgets[opt["key"]] = widget
            elif kind == "str":
                widget = QLineEdit()
                widget.setText(opt.get("default", ""))
                if opt.get("placeholder"):
                    widget.setPlaceholderText(opt["placeholder"])
                self.options_layout.addRow(opt["label"] + " :", widget)
                self.option_widgets[opt["key"]] = widget
            elif kind == "choice":
                widget = QComboBox()
                widget.addItems(opt.get("choices", []))
                if opt.get("default") in opt.get("choices", []):
                    widget.setCurrentText(opt["default"])
                self.options_layout.addRow(opt["label"] + " :", widget)
                self.option_widgets[opt["key"]] = widget

    def _browse_files(self):
        exts = " ".join(f"*{e}" for e in self.current_tool.get("extensions", []))
        filt = f"Fichiers compatibles ({exts});;Tous les fichiers (*)" if exts else "Tous les fichiers (*)"
        files, _ = QFileDialog.getOpenFileNames(self, "Choisir des fichiers", str(Path.home()), filt)
        for f in files:
            self.file_list.add_unique_file(f)

    def _collect_options(self) -> dict:
        values = {}
        for key, widget in self.option_widgets.items():
            if isinstance(widget, QSpinBox):
                values[key] = widget.value()
            elif isinstance(widget, QCheckBox):
                values[key] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                values[key] = widget.text()
            elif isinstance(widget, QComboBox):
                values[key] = widget.currentText()
        return values

    def _run_tool(self):
        files = [self.file_list.item(i).text() for i in range(self.file_list.count())]
        if not files and not self.current_tool.get("allow_empty_files", False):
            self.log_box.append("Ajoute d'abord au moins un fichier.")
            return

        self.run_btn.setEnabled(False)
        suffix = f" ({len(files)} fichier(s))" if files else ""
        self.log_box.append(f"--- {self.current_tool['name']}{suffix} ---")
        options = self._collect_options()
        mode = self.current_tool.get("mode", "per_file")

        self.worker = WorkerThread(self.current_tool["runner"], files, options, mode=mode)
        self.worker.log_signal.connect(self.log_box.append)
        self.worker.finished_signal.connect(self._on_finished)
        self.worker.start()

    def _on_finished(self, folder: str):
        self.run_btn.setEnabled(True)
        if folder:
            self.last_output_folder = folder
            self.open_folder_btn.setEnabled(True)
        self.log_box.append("Terminé.\n")

    def _open_last_folder(self):
        if self.last_output_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.last_output_folder))


if __name__ == "__main__":
    set_macos_app_name(APP_NAME)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))
    window = ToolboxWindow()
    window.show()
    sys.exit(app.exec())
