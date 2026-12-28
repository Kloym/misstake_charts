"""Встроенное окно Chromium. Отдельный непостоянный профиль на каждый запуск."""
import os
import sys
from concurrent.futures import Future, TimeoutError
from pathlib import Path

import PySide6
from PySide6.QtCore import QObject, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox

from operator_app.journal import JournalError


def verify_runtime():
    qt = Path(PySide6.__file__).parent
    files = ("QtWebEngineProcess.exe", "Qt6WebEngineCore.dll", "plugins/platforms/qwindows.dll",
             "resources/icudtl.dat", "resources/v8_context_snapshot.bin",
             "resources/qtwebengine_resources.pak", "resources/qtwebengine_resources_100p.pak",
             "resources/qtwebengine_resources_200p.pak", "translations/qtwebengine_locales/en-US.pak")
    if os.name == "nt" and any(not (qt / name).is_file() for name in files):
        raise JournalError("Встроенный движок повреждён. Замените Kartoteka.exe полной сборкой.")


class LocalOnly(QWebEngineUrlRequestInterceptor):
    def __init__(self, origin, parent):
        super().__init__(parent)
        self.port = origin.port()

    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() != "http" or url.host() != "127.0.0.1" or url.port() != self.port:
            info.block(True)


class SessionPage(QWebEnginePage):
    def javaScriptConfirm(self, origin, message):
        # Chromium вызывает подтверждение при закрытии с несохранённым вводом.
        box = QMessageBox(QMessageBox.Icon.Warning, "Картотека",
                          "Есть несохранённые изменения. Закрыть окно и потерять их?",
                          parent=self.parent())
        leave = box.addButton("Закрыть", QMessageBox.ButtonRole.DestructiveRole)
        stay = box.addButton("Вернуться", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(stay)
        box.exec()
        return box.clickedButton() == leave


class SessionView(QWebEngineView):
    closing = False

    def closeEvent(self, event):
        if self.closing:
            event.accept()
        else:
            event.ignore()
            self.page().triggerAction(QWebEnginePage.WebAction.RequestClose)

    def finish_close(self):
        self.closing = True
        self.close()

    def load_finished(self, ok):
        if not ok and not self.closing:
            QMessageBox.critical(self, "Картотека", "Не удалось открыть интерфейс. Перезапустите программу.")
            self.finish_close()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        actions = QWebEnginePage.WebAction
        for action in (actions.Undo, actions.Redo, actions.Cut, actions.Copy, actions.Paste, actions.SelectAll):
            item = self.page().action(action)
            if item.isEnabled():
                menu.addAction(item)
        if not menu.isEmpty():
            menu.exec(event.globalPos())
        menu.deleteLater()


class WindowCommands(QObject):
    """HTTP работает в фоновых потоках. Действия с окном выполняет поток Qt."""
    requested = Signal(object)

    def __init__(self, view, native):
        super().__init__()
        self.view = view
        self.native = native
        self.previous = None
        self.requested.connect(self._apply)

    def resize(self, narrow):
        return self._send(True, narrow)

    def set_topmost(self, narrow):
        return self._send(False, narrow)

    def _send(self, resize, narrow):
        result = Future()
        self.requested.emit((resize, narrow, result))
        try:
            return result.result(timeout=3)
        except TimeoutError:
            result.cancel()
            return False

    @Slot(object)
    def _apply(self, command):
        resize, narrow, result = command
        if not result.set_running_or_notify_cancel():
            return
        try:
            view = self.view
            if resize:
                if narrow:
                    if self.previous is None:
                        self.previous = (view.geometry(), view.isMaximized())
                    if view.isMaximized():
                        view.showNormal()
                    bounds = view.geometry()
                    bounds.setLeft(bounds.right() - 386 + 1)
                    view.setGeometry(bounds)
                elif self.previous:
                    bounds, maximized = self.previous
                    if maximized:
                        view.showMaximized()
                    else:
                        view.setGeometry(bounds)
                else:
                    area = view.screen().availableGeometry()
                    view.resize(min(1140, area.width() - 24), view.height())
            if not narrow:
                self.previous = None
            # После создания поверхности Chromium дескриптор Qt может измениться.
            self.native.hwnd = int(view.winId())
            pinned = self.native.set_topmost(narrow)
            result.set_result(pinned if not resize else (view.width() <= 895) == narrow)
        except (RuntimeError, OSError):
            result.set_result(False)


def run_window(settings, serve, window):
    verify_runtime()
    app = QApplication([sys.executable])
    app.setApplicationName("Картотека")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("ui") / "kartoteka.ico")))
    profile = QWebEngineProfile(app)
    profile.downloadRequested.connect(lambda request: request.cancel())
    view = SessionView()
    view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    page = SessionPage(profile, view)
    view.setPage(page)
    for attribute in (QWebEngineSettings.WebAttribute.NavigateOnDropEnabled,
                      QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows):
        page.settings().setAttribute(attribute, False)
    view.setWindowTitle("Картотека")
    view.titleChanged.connect(view.setWindowTitle)
    page.windowCloseRequested.connect(view.finish_close)
    view.loadFinished.connect(view.load_finished)
    area = app.primaryScreen().availableGeometry()
    view.setMinimumSize(320, min(500, area.height() - 48))
    view.resize(min(1140, area.width() - 24), min(658, area.height() - 48))
    view.show()
    window.pid = os.getpid()
    commands = WindowCommands(view, window)
    with serve(settings, commands) as url:
        origin = QUrl(url)
        local_only = LocalOnly(origin, profile)
        profile.setUrlRequestInterceptor(local_only)
        view.load(origin)
        return app.exec()
