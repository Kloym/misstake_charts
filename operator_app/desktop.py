"""Окно приложения. Слушатель существует только на 127.0.0.1 до закрытия окна."""
from __future__ import annotations

import argparse
import ctypes
import hmac
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from operator_app.journal import JournalError, confirm, load_settings


def base_dir():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def resources():
    ui = (Path(sys._MEIPASS) / "operator_app" if getattr(sys, "frozen", False)
          else Path(__file__).resolve().parent) / "ui"
    parts = [(ui / name).read_text("utf-8") for name in ("connect.js", "elements.js", "view.js")]
    script = "(async () => {\n'use strict';\n" + "\n".join(parts) + "\n})().catch(() => {document.getElementById('frame').textContent='Не удалось открыть сеанс. Перезапустите программу.'})"
    css = "\n".join((ui / f).read_text("utf-8") for f in ("style.css", "responsive.css", "desktop.css"))
    assets = {
        "/": ("text/html; charset=utf-8", (ui / "index.html").read_bytes()),
        "/app.js": ("text/javascript; charset=utf-8", script.encode()),
        "/ui.css": ("text/css; charset=utf-8", css.encode()),
        "/font.ttf": ("font/ttf", (ui / "geologica.ttf").read_bytes()),
        "/night.jpg": ("image/jpeg", (ui / "scene2.jpg").read_bytes()),
        "/dusk.jpg": ("image/jpeg", (ui / "scene0.jpg").read_bytes()),
        "/favicon.ico": ("image/x-icon", (ui / "kartoteka.ico").read_bytes()),
    }
    return assets


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Не протоколируем номера карт, запросы и параметры сеанса.

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, code, body=b"", content_type="application/json; charset=utf-8"):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self'; font-src 'self'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send(403)
        asset = self.server.assets.get(self.path)
        if not asset:
            return self.send(404)
        kind, data = asset
        self.send(200, data, kind)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or not hmac.compare_digest(self.headers.get("X-Session", "").encode(), self.server.token.encode())):
            return self.send(403)
        if self.path not in ("/start", "/confirm", "/size"):
            return self.send(404)
        try:
            n = int(self.headers.get("Content-Length", "-1"))
            if not 0 < n <= 1024 * 1024 or self.headers.get_content_type() != "application/json":
                return self.send(400)
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict):
                return self.send(400)
        except (ValueError, RecursionError):
            return self.send(400)
        settings = self.server.settings
        if self.path == "/start":
            return self.send(200, {"test": settings.test, "staff": [
                {"name": name, "departments": deps} for name, deps in settings.staff.items()]})
        if self.path == "/size":
            narrow = data.get("narrow")
            window = self.server.window
            ok = window is not None and isinstance(narrow, bool) and window.resize(narrow)
            return self.send(200, {"resized": ok})
        try:
            result = confirm(settings, data.get("operator"), data.get("department"),
                             data.get("day"), data.get("cards"))
        except JournalError as exc:
            return self.send(409, {"error": str(exc)})
        except Exception:
            return self.send(500, {"error": "Не удалось записать книгу. Проверьте папку и повторите операцию."})
        self.send(200, result)


class WindowServer(ThreadingHTTPServer):
    daemon_threads = False  # Дожидаемся начатой записи при закрытии приложения.
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # При закрытии браузера соединение может завершиться раньше ответа.
        if not isinstance(sys.exc_info()[1], (OSError, TimeoutError)) and sys.stderr:
            super().handle_error(request, client_address)


@contextmanager
def serve(settings, window=None):
    with WindowServer(("127.0.0.1", 0), Handler) as server:
        server.assets = resources()
        server.settings = settings
        server.window = window
        server.host = "127.0.0.1:" + str(server.server_port)
        server.token = secrets.token_urlsafe(32)
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .15}, daemon=True)
        worker.start()
        try:
            yield f"http://{server.host}/#{server.token}"
        finally:
            server.shutdown()
            worker.join()


def find_browser():
    for relative in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            if os.environ.get(env):
                path = Path(os.environ[env]) / relative
                if path.is_file():
                    return str(path)
    raise JournalError("Нужен Microsoft Edge или Google Chrome для отображения окна.")


class AppWindow:
    """Изменяем размер только собственного окна с отдельным профилем."""

    def __init__(self):
        self.pid = None
        self.previous = None

    def resize(self, narrow):
        if not self.pid or os.name != "nt":
            return False
        from ctypes import wintypes as wt
        user = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def find(hwnd, _):
            pid = wt.DWORD()
            user.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
            if pid.value == self.pid and user.IsWindowVisible(wt.HWND(hwnd)):
                title = ctypes.create_unicode_buffer(256)
                user.GetWindowTextW(wt.HWND(hwnd), title, len(title))
                if "Картотека" in title.value:
                    found.append(wt.HWND(hwnd))
                    return False
            return True

        user.EnumWindows(find, 0)
        if not found:
            return False
        hwnd = found[0]
        if user.IsZoomed(hwnd):
            user.ShowWindow(hwnd, 9)
        r = wt.RECT()
        if not user.GetWindowRect(hwnd, ctypes.byref(r)):
            return False
        if narrow:
            self.previous = (r.left, r.top, r.right - r.left, r.bottom - r.top)
            size = (r.right - 402, r.top, 402, r.bottom - r.top)
        else:
            size = self.previous or (30, 15, 1156, 698)
        return bool(user.SetWindowPos(hwnd, None, *size, 0x0014))


def open_window(url, window):
    browser = find_browser()
    with tempfile.TemporaryDirectory(prefix="Kartoteka-", ignore_cleanup_errors=True) as profile:
        command = [browser, "--app=" + url, "--user-data-dir=" + profile,
                   "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
                   "--disable-extensions", "--disable-sync", "--disable-background-networking",
                   "--disable-component-update", "--window-size=1156,698"]
        with subprocess.Popen(command, cwd=profile) as proc:
            window.pid = proc.pid
            try:
                if proc.wait():
                    raise JournalError("Не удалось открыть окно. Проверьте запуск Edge или Chrome.")
            finally:
                window.pid = None


def main():
    parser = argparse.ArgumentParser(description="Картотека")
    parser.add_argument("--check", action="store_true", help="Проверить сборку и настройки без записи")
    args = parser.parse_args()
    try:
        settings = load_settings(base_dir() / "settings.json")
        window = AppWindow()
        with serve(settings, window) as url:
            if not args.check:
                open_window(url, window)
            else:
                # Проба из упакованного EXE никогда не касается рабочей книги.
                from operator_app.journal import Settings, read_journal
                with tempfile.TemporaryDirectory() as temp:
                    sample = Settings(True, Path(temp) / "check.xlsx", {"Тест": ("Отделение",)})
                    confirm(sample, "Тест", "Отделение", "2020-01-01", ["000123"])
                    if read_journal(sample.path)[0][0] != "000123":
                        return 1
        return 0
    except Exception as exc:
        msg = str(exc) if isinstance(exc, JournalError) else "Ошибка запуска программы. Проверьте локальные файлы и разрешения."
        if args.check:
            if sys.stderr:
                print(msg, file=sys.stderr)
        elif os.name == "nt":
            ctypes.windll.user32.MessageBoxW(None, msg, "Картотека", 0x10)
        else:
            print(msg, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
