"""
Keeps an installed copy of SortSense up to date.

The newest published release on GitHub is looked up, downloaded in the background and checked
against the SHA-256 that GitHub reports for it. On Windows it is installed when SortSense closes;
on Ubuntu installing needs a password, so it waits until the user asks. The request carries
nothing about the user or their files, and the user can turn it off.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from app import __version__
from app.config import settings

logger = logging.getLogger(__name__)

REPOSITORY = "aadiur/sortsense-extended"  # installed copies follow the releases of this repository
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
FILES = {"win32": "SortSense-Setup.exe", "linux": "SortSense.deb"}
FIRST_CHECK, EVERY = 8, 6 * 3600  # seconds
MAX_BYTES = 1_000_000_000


def parse_version(text: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return tuple(int(n) for n in match.groups()) if match else None


def is_installed() -> bool:
    """Only the packaged app updates itself; a copy of the source code is updated with git."""
    return bool(getattr(sys, "frozen", False)) and sys.platform in FILES


def _open(url: str):
    if not url.startswith("https://"):
        raise ValueError(f"Not a secure address: {url}")
    context = ssl.create_default_context()
    bundle = Path("/etc/ssl/certs/ca-certificates.crt")
    if sys.platform == "linux" and bundle.exists():  # the packaged Python does not know where Ubuntu keeps them
        context.load_verify_locations(bundle)
    request = urllib.request.Request(url, headers={"User-Agent": "SortSense", "Accept": "application/vnd.github+json"
                                                   if url == LATEST else "application/octet-stream"})
    return urllib.request.urlopen(request, timeout=30, context=context)


def _sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Updater:
    """States: off, idle, checking, downloading, ready, failed."""

    def __init__(self, installed: bool | None = None) -> None:
        self.installed = is_installed() if installed is None else installed
        self.state, self.version, self.checked_at = "idle", None, None
        self.restart = False
        self._file: Path | None = None
        self._digest = ""
        self._stop, self._wake = threading.Event(), threading.Event()
        self._busy = threading.Lock()

    def start(self) -> None:
        if self.installed:
            threading.Thread(target=self._run, daemon=True, name="sortsense-updates").start()

    def _run(self) -> None:
        self._wake.wait(FIRST_CHECK)
        while not self._stop.is_set():
            asked = self._wake.is_set()
            self._wake.clear()
            if asked or settings.auto_update:
                self.check()
            self._wake.wait(EVERY)

    def check_soon(self) -> None:
        if self.state not in ("checking", "downloading", "ready"):
            self.state = "checking"
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def status(self) -> dict:
        return {"installed": self.installed, "state": self.state, "version": self.version,
                "checked_at": self.checked_at, "needs_password": sys.platform == "linux"}

    def check(self) -> None:
        """Look for a newer release and download it. Never raises: no internet is an ordinary situation."""
        with self._busy:
            if self.state == "ready":
                return
            self.state = "checking"
            try:
                with _open(LATEST) as answer:
                    release = json.loads(answer.read(5_000_000))
                self.checked_at = time.time()
                newest = parse_version(str(release.get("tag_name", "")))
                if newest is None or newest <= parse_version(__version__):
                    self.state = "idle"
                    return
                name = FILES[sys.platform]
                asset = next((a for a in release.get("assets", []) if a.get("name") == name), None)
                digest = str((asset or {}).get("digest") or "")
                if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                    raise ValueError(f"The release has no {name} that can be verified")
                self.version, self.state = ".".join(map(str, newest)), "downloading"
                self._digest = digest.removeprefix("sha256:")
                self._file = self._download(asset["browser_download_url"], name)
                self.state = "ready"
                logger.info("Version %s is ready to be installed", self.version)
            except urllib.error.HTTPError as exc:
                self.state = "idle" if exc.code == 404 else "failed"  # 404: nothing was published yet
                self.checked_at = time.time()
                logger.info("Checked for updates: %s", exc)
            except Exception as exc:
                self.state = "failed"
                logger.info("Could not check for updates: %s", exc)

    def _download(self, url: str, name: str) -> Path:
        folder = settings.state_file.with_name("updates")
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        if target.is_file() and _sha256(target) == self._digest:  # downloaded earlier, not installed yet
            return target
        part, size = target.with_name(name + ".part"), 0
        with _open(url) as answer, open(part, "wb") as out:
            while chunk := answer.read(1 << 20):
                size += len(chunk)
                if self._stop.is_set() or size > MAX_BYTES:
                    raise ValueError("The download was stopped")
                out.write(chunk)
        if _sha256(part) != self._digest:
            part.unlink(missing_ok=True)
            raise ValueError("The downloaded file is damaged")
        os.replace(part, target)
        return target

    def finish(self) -> None:
        """Called when SortSense has closed: install what is ready."""
        self.stop()
        ready = self.state == "ready" and self._file is not None
        if not ready or not (self.restart or (sys.platform == "win32" and settings.auto_update)):
            return
        try:
            if _sha256(self._file) != self._digest:
                raise ValueError("The downloaded file has changed")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
            if sys.platform == "win32":
                self._install_on_windows(env)
            else:
                self._install_on_linux(env)
        except Exception:
            logger.exception("The update could not be installed")

    def _install_on_windows(self, env: dict) -> None:
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)  # the installer must not load our bundled libraries
        command = [str(self._file), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
        if self.restart:
            command.append("/RELAUNCH=1")
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(command, env=env, close_fds=True, creationflags=flags, cwd=str(self._file.parent))

    def _install_on_linux(self, env: dict) -> None:
        env.pop("LD_LIBRARY_PATH", None)
        if original := env.pop("LD_LIBRARY_PATH_ORIG", None):
            env["LD_LIBRARY_PATH"] = original
        result = subprocess.run(["pkexec", "apt-get", "install", "-y", str(self._file)], env=env,
                                capture_output=True, text=True)
        if result.returncode:  # the password was not given, for example: open the old version again
            logger.warning("Update not installed (%s): %s", result.returncode, result.stderr.strip()[-500:])
        subprocess.Popen([sys.executable], env=env, start_new_session=True)
