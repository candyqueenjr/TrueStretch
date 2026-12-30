"""Where English becomes the player's language: the Qt calls that put text on the screen.

`install()` wraps them once, the first time another language than English is shown. For a player who stays in English nothing is
wrapped at all. Constructors aren't covered (Qt reads their text in C++): use `setText`, or `tr()` around the text."""

import functools

from PySide6 import QtGui, QtWidgets
from PySide6.QtCore import QTranslator

from .. import language
from ..language import Done, tr

_done = False

# class -> the methods whose text arguments a player reads
SHOWN = {
    QtWidgets.QLabel: ("setText",),
    QtWidgets.QAbstractButton: ("setText",),
    QtWidgets.QWidget: ("setToolTip", "setWindowTitle", "setAccessibleName", "setAccessibleDescription"),
    QtWidgets.QTabBar: ("addTab", "setTabText"),
    QtWidgets.QTabWidget: ("addTab", "setTabText"),
    QtWidgets.QMenu: ("addAction",),
    QtWidgets.QComboBox: ("addItem", "setItemText"),
    QtWidgets.QLineEdit: ("setPlaceholderText",),
    QtWidgets.QMessageBox: ("setText", "setInformativeText", "addButton"),
    QtWidgets.QTreeWidget: ("setHeaderLabels",),
    QtWidgets.QTableWidget: ("setHorizontalHeaderLabels",),
    QtWidgets.QSystemTrayIcon: ("setToolTip", "showMessage"),
    QtGui.QAction: ("setText", "setToolTip"),
    QtGui.QPainter: ("drawText",),
    QtGui.QFontMetrics: ("horizontalAdvance", "elidedText"),
    QtGui.QFontMetricsF: ("horizontalAdvance", "elidedText"),
}
ASKED = {
    QtWidgets.QMessageBox: ("question", "information", "warning", "critical"),
    QtWidgets.QFileDialog: ("getExistingDirectory", "getSaveFileName"),
}


def _own(value):
    if type(value) is str:
        return tr(value)
    if type(value) is list and value and all(isinstance(v, str) for v in value):
        return [tr(v) for v in value]
    return value


def _wrap(real, keeps=False, first=False):
    """keeps: what comes back is in the player's language already. first: only the first text is shown, the rest is data."""
    @functools.wraps(real, assigned=("__name__", "__doc__"), updated=())
    def shown(*args, **kwargs):
        if language.code() != "en":
            args = tuple(a if first and i > 1 else _own(a) for i, a in enumerate(args))
            kwargs = {k: _own(v) for k, v in kwargs.items()}
        out = real(*args, **kwargs)
        return Done(out) if keeps and isinstance(out, str) else out
    return shown


def _wrap_asked(real, folder):
    """QMessageBox.question(...) and the file windows are asked on the class. A folder or file name in them stays as it is."""
    def shown(*args, **kwargs):
        if language.code() != "en":
            args = tuple(a if folder and i == 2 else _own(a) for i, a in enumerate(args))
        return real(*args, **kwargs)
    return staticmethod(shown)


class QtWords(QTranslator):
    """The few words Qt writes by itself (the buttons of a plain question, a text field's menu)."""
    WORDS = {"es": {"&Yes": "&Sí", "&No": "&No", "OK": "Aceptar", "Cancel": "Cancelar", "Close": "Cerrar", "&Copy": "&Copiar",
                    "Cu&t": "Cor&tar", "&Paste": "&Pegar", "Select All": "Seleccionar todo", "&Undo": "&Deshacer",
                    "&Redo": "&Rehacer", "Delete": "Borrar", "Copy &Link Location": "Copiar &enlace"}}

    def translate(self, _context, text, _hint=None, _n=-1):
        return self.WORDS.get(language.code(), {}).get(text, "")

    def isEmpty(self):                  # noqa: N802 (Qt name)
        return False


def install():
    """Wrap the calls above (once per process)."""
    global _done
    if _done:
        return
    _done = True
    for cls, names in SHOWN.items():
        for name in names:
            setattr(cls, name, _wrap(getattr(cls, name), name == "elidedText", name == "addItem"))
    for cls, names in ASKED.items():
        for name in names:
            setattr(cls, name, _wrap_asked(getattr(cls, name), cls is QtWidgets.QFileDialog))


_words = None


def use(choice):
    """Show the app in this language from now on ('auto', 'en', 'es'). Texts already on the screen change when they're set again."""
    global _words
    code = language.use(choice)
    if code != "en":
        install()
    app = QtWidgets.QApplication.instance()
    if app is not None:
        if _words is None and code != "en":
            _words = QtWords(app)
        if _words is not None:
            (app.installTranslator if code != "en" else app.removeTranslator)(_words)
    return code
