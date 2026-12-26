"""
The SortSense window.

The screens (app/web) are shown in the system's web view: WebView2 on Windows, Qt WebEngine on
Linux. They talk to the engine through the local API on a random port of this computer. Every
request must carry a key that only this window knows, so no other program or user can move files.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import urllib.request
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.responses import PlainTextResponse, RedirectResponse, Response

from app import __version__
from app.config import settings
from app.instance import acquire, release
from app.logs import setup_logging
from app.resources import get_resource_path
from app.storage import read_json_object, write_json
from app.updates import Updater

logger = logging.getLogger(__name__)

TITLE = "SortSense"
COOKIE = "sortsense_key"
BACKGROUND = {"light": "#e4d6bb", "dark": "#151618"}


class KeyRequired:
    """ASGI middleware: the first page is opened with ?key=..., everything after it with a cookie."""

    def __init__(self, app: Any, key: str) -> None:
        self.app, self.key = app, key

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        given = parse_qs(scope["query_string"].decode("latin-1")).get("key", [""])[0]
        if self._right(given) and scope["path"] == "/":
            response = RedirectResponse("/", 303)
            response.set_cookie(COOKIE, self.key, httponly=True, samesite="strict")
            return await response(scope, receive, send)
        headers = {k: v.decode("latin-1") for k, v in scope["headers"]}
        cookie = SimpleCookie(headers.get(b"cookie", "")).get(COOKIE)
        if not self._right(cookie.value if cookie else headers.get(b"x-sortsense-key", "")):
            return await PlainTextResponse("Open SortSense from its own window.", 403)(scope, receive, send)
        await self.app(scope, receive, send)

    def _right(self, given: str) -> bool:
        return hmac.compare_digest(given.encode(), self.key.encode())


# -- what only the window can do -----------------------------------------------------
router = APIRouter(prefix="/app")


def _welcome_file() -> Path:
    return settings.state_file.with_name(".welcome_shown")


def _session_file() -> Path:
    return settings.state_file.with_name("window.json")


@router.get("/state")
def state(request: Request) -> dict:
    window = getattr(request.app.state, "window", None)
    return {"version": __version__, "first_run": not _welcome_file().exists(), "can_browse": window is not None}


@router.get("/theme.js")
def theme_script() -> Response:
    """Loaded before the page is drawn, so that it never flashes in the wrong colours."""
    choice = json.dumps(settings.theme)
    return Response("{const t=" + choice + ";document.documentElement.dataset.theme="
                    "t==='system'?(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'):t}",
                    media_type="text/javascript", headers={"Cache-Control": "no-store"})


@router.post("/welcomed", status_code=204)
def welcomed() -> None:
    try:
        _welcome_file().parent.mkdir(parents=True, exist_ok=True)
        _welcome_file().write_text("SortSense first run completed", encoding="utf-8")
    except OSError as exc:
        logger.warning("The welcome page will be shown again: %s", exc)


@router.post("/ready", status_code=204)
def ready(request: Request) -> None:
    """The first screen is drawn."""
    if event := getattr(request.app.state, "ready", None):
        event.set()


@router.post("/show", status_code=204)
def show(request: Request) -> None:
    """SortSense was opened again: bring this window to the front."""
    window = getattr(request.app.state, "window", None)
    if window is not None:
        if request.app.state.minimized:
            window.restore()
        window.show()


@router.post("/choose-folder")
def choose_folder(request: Request, start: str = "") -> dict:
    window = getattr(request.app.state, "window", None)
    if window is None:
        raise HTTPException(409, "Folders can only be chosen in the SortSense window.")
    import webview
    folder = Path(start) if start else Path.home()
    while not folder.is_dir() and folder != folder.parent:
        folder = folder.parent
    chosen = window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(folder))
    return {"path": str(Path(chosen[0])) if chosen else None}


def _updater(request: Request) -> Updater:
    return getattr(request.app.state, "updater", None) or Updater(installed=False)


@router.get("/update")
def update_status(request: Request) -> dict:
    return _updater(request).status()


@router.post("/update/check")
def check_for_update(request: Request) -> dict:
    updater = _updater(request)
    if not updater.installed:
        raise HTTPException(409, "This copy runs from its source code. Update it with git pull.")
    updater.check_soon()
    return updater.status()


@router.post("/update/install", status_code=204)
def install_update(request: Request) -> None:
    """Close, install the version that is ready, and open again."""
    updater, window = _updater(request), getattr(request.app.state, "window", None)
    if updater.state != "ready" or window is None:
        raise HTTPException(409, "There is no update to install.")
    updater.restart = True
    threading.Timer(0.4, window.destroy).start()  # after this answer has been sent


class Moved(BaseModel):
    operation_id: str


@router.post("/open-folder", status_code=204)
def open_folder(moved: Moved, request: Request) -> None:
    """Show the folder a file was moved to. Takes an operation, not a path, so it opens nothing else."""
    engine = getattr(request.app.state, "engine", None)
    record = engine.history.get_record(moved.operation_id) if engine else None
    folder = Path(record.destination_path).parent if record else None
    if folder is None or not folder.is_dir():
        raise HTTPException(404, "This folder no longer exists.")
    if sys.platform == "win32":
        os.startfile(folder)  # noqa: S606 - a folder, never a file
    else:
        clean = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}  # not our bundled libraries
        if "LD_LIBRARY_PATH_ORIG" in os.environ:
            clean["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
        subprocess.Popen(["xdg-open", str(folder)], env=clean, start_new_session=True)


# -- server and window -----------------------------------------------------------------
class Server:
    """The API and the screens on 127.0.0.1, in a background thread."""

    def __init__(self, engine: Any) -> None:
        import uvicorn

        from app.api import app
        self.app = app
        self.key = secrets.token_urlsafe(32)
        self.ready = threading.Event()
        app.state.engine, app.state.ready, app.state.window = engine, self.ready, None
        self._socket = socket.create_server(("127.0.0.1", 0))
        self.port = self._socket.getsockname()[1]
        self._server = uvicorn.Server(uvicorn.Config(KeyRequired(app, self.key), log_config=None, access_log=False,
                                                     loop="asyncio", http="h11", ws="none", lifespan="off"))
        self._thread = threading.Thread(target=self._server.run, args=([self._socket],), daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?key={self.key}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.should_exit = True
        self._server.force_exit = True
        self._thread.join(timeout=3)
        self.app.state.engine = self.app.state.window = self.app.state.ready = None


def _prepare_web_view() -> str:
    """The web view to use. Raises when this computer has none."""
    if sys.platform == "win32":
        from webview.platforms import winforms
        if winforms.renderer != "edgechromium":  # the old Internet Explorer view cannot show these screens
            raise RuntimeError("Microsoft Edge WebView2 is not installed")
        return "edgechromium"
    os.environ.setdefault("QT_API", "pyside6")
    # Chromium's sandbox cannot start as root or where the system forbids user namespaces (Ubuntu 24.04).
    # Only SortSense's own screens are ever shown here, and they may load nothing from elsewhere.
    restricted = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
    if os.geteuid() == 0 or (restricted.exists() and restricted.read_text().strip() == "1"):
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    from qtpy import QtWebEngineWidgets  # noqa: F401 - fails here, where it can be handled
    return "qt"


def open_window(server: Server, on_start: Callable[[Any], None] | None = None) -> None:
    """Show the window and return when it is closed."""
    gui = _prepare_web_view()
    import webview
    dark = settings.theme == "dark"
    window = webview.create_window(TITLE, server.url, width=1240, height=820, min_size=(880, 580),
                                   background_color=BACKGROUND["dark" if dark else "light"], text_select=True)
    app = server.app
    app.state.window, app.state.minimized = window, False
    window.events.minimized += lambda: setattr(app.state, "minimized", True)
    for shown in (window.events.restored, window.events.maximized):
        shown += lambda: setattr(app.state, "minimized", False)
    icon = "assets/icon.ico" if sys.platform == "win32" else "assets/icon.png"  # Windows refuses anything else
    webview.start(on_start, (window,) if on_start else None, gui=gui, icon=str(get_resource_path(icon)))


def _tell(message: str) -> None:
    """A message box that works without the window. Not logged: it may hold the key."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x40)
    else:
        print(message, file=sys.stderr)


def _use_browser(server: Server) -> None:
    """No web view on this computer: the same screens in the browser, until the user ends it."""
    import webbrowser
    webbrowser.open(server.url)
    _tell("SortSense is open in your browser, because the Microsoft Edge WebView2 part of Windows is missing.\n\n"
          "Keep this message open while you use it. OK closes SortSense."
          if sys.platform == "win32" else f"SortSense is open in your browser: {server.url}\nPress Ctrl-C to close it.")
    if sys.platform != "win32":
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


def _show_running_copy() -> bool:
    session = read_json_object(_session_file())
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{int(session['port'])}/app/show", method="POST",
                                         headers={"X-SortSense-Key": str(session["key"])})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=3):
            return True
    except (OSError, KeyError, ValueError, TypeError):
        return False


def _save_session(server: Server) -> None:
    path = _session_file()
    try:
        write_json(path, {"port": server.port, "key": server.key})
        path.chmod(0o600)
    except OSError as exc:
        logger.warning("A second start will not find this window: %s", exc)


def run() -> int:
    setup_logging()
    if not acquire():
        if not _show_running_copy():
            _tell("SortSense is already running.")
        return 0
    from app.engine import SortSenseEngine
    engine = SortSenseEngine()
    server = Server(engine)
    updater = server.app.state.updater = Updater()
    try:
        engine.start()
        server.start()
        _save_session(server)
        updater.start()
        try:
            open_window(server)
        except Exception:
            logger.exception("The window could not be opened")
            _use_browser(server)
    finally:
        _session_file().unlink(missing_ok=True)
        engine.stop(timeout=1.0)
        server.stop()
        server.app.state.updater = None
    release()  # the updated copy may start before this one is gone
    updater.finish()
    return 0
