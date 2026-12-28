"""
Keeps an installed copy of SortSense up to date.

The newest published release on GitHub is looked up, downloaded in the background and checked
against the SHA-256 published with it. The release pages are used rather than GitHub's API, which
allows only 60 requests an hour for everyone behind one address (a college, an office). A download
that was cut off goes on where it stopped. On Windows it is installed when SortSense closes;
on Ubuntu installing needs a password, so it waits until the user asks. The request carries
nothing about the user or their files. SORTSENSE_AUTO_UPDATE=false turns it off.
"""
from __future__ import annotations

import hashlib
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
LATEST = f"https://github.com/{REPOSITORY}/releases/latest"  # leads to .../releases/tag/v1.2.3
SUMS = "SHA256SUMS.txt"
FILES = {"win32": "SortSense-Setup.exe", "linux": "SortSense.deb"}
FIRST_CHECK, EVERY = 8, 30 * 60  # seconds
AFTER_FAILURE = (60, 5 * 60, 15 * 60)
MAX_BYTES = 1_000_000_000


def parse_version(text: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return tuple(int(n) for n in match.groups()) if match else None


def is_installed() -> bool:
    """Only the packaged app updates itself; a copy of the source code is updated with git."""
    return bool(getattr(sys, "frozen", False)) and sys.platform in FILES


def _contexts() -> list[ssl.SSLContext]:
    """The certificates of this computer, then our own list: a fresh Windows does not have them all yet."""
    system = ssl.create_default_context()
    bundle = Path("/etc/ssl/certs/ca-certificates.crt")
    if sys.platform == "linux" and bundle.exists():  # the packaged Python does not know where Ubuntu keeps them
        system.load_verify_locations(bundle)
    try:
        import certifi
        return [system, ssl.create_default_context(cafile=certifi.where())]
    except (ImportError, OSError):
        return [system]


def _open(url: str, start: int = 0, head: bool = False):
    if not url.startswith("https://"):
        raise ValueError(f"Not a secure address: {url}")
    headers = {"User-Agent": "SortSense"} | ({"Range": f"bytes={start}-"} if start else {})
    request = urllib.request.Request(url, headers=headers, method="HEAD" if head else "GET")
    contexts = _contexts()
    for context in contexts:
        try:
            return urllib.request.urlopen(request, timeout=30, context=context)
        except urllib.error.HTTPError:
            raise
        except urllib.error.URLError as exc:
            if not isinstance(exc.reason, ssl.SSLCertVerificationError) or context is contexts[-1]:
                raise
    raise AssertionError("unreachable")


def _sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Updater:
    """States: off, idle, checking, downloading, ready, failed."""

    def __init__(self, installed: bool | None = None) -> None:
        self.installed = is_installed() if installed is None else installed
        self.state, self.version, self.checked_at = "idle", None, None
        self.restart = False
        self.updated = False      # this is the first start of a newer version
        self._file: Path | None = None
        self._digest = ""
        self._stop = threading.Event()
        self._busy = threading.Lock()

    def start(self) -> None:
        if self.installed:
            self.updated = self._is_newer_than_last_time()
            threading.Thread(target=self._run, daemon=True, name="sortsense-updates").start()

    def _run(self) -> None:
        self._stop.wait(FIRST_CHECK)
        failures = 0
        while not self._stop.is_set():
            if settings.auto_update:
                self.check()
            failures = failures + 1 if self.state == "failed" else 0
            self._stop.wait(AFTER_FAILURE[min(failures, len(AFTER_FAILURE)) - 1] if failures else EVERY)

    def _folder(self) -> Path:
        folder = settings.state_file.with_name("updates")
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _is_newer_than_last_time(self) -> bool:
        try:
            note = self._folder() / "version.txt"
            before = parse_version(note.read_text(encoding="utf-8")) if note.is_file() else None
            note.write_text(__version__, encoding="utf-8")
            return before is not None and before < parse_version(__version__)
        except OSError:
            return False

    def stop(self) -> None:
        self._stop.set()

    def status(self) -> dict:
        return {"installed": self.installed, "state": self.state, "version": self.version,
                "checked_at": self.checked_at, "updated": self.updated, "needs_password": sys.platform == "linux"}

    def check(self) -> None:
        """Look for a newer release and download it. Never raises: no internet is an ordinary situation."""
        with self._busy:
            if self.state == "ready":
                return
            self.state = "checking"
            try:
                with _open(LATEST, head=True) as answer:
                    newest = parse_version(answer.geturl().rsplit("/", 1)[-1])
                self.checked_at = time.time()
                if newest is None or newest <= parse_version(__version__):
                    self.state = "idle"
                    return
                name, self.version = FILES[sys.platform], ".".join(map(str, newest))
                files = f"https://github.com/{REPOSITORY}/releases/download/v{self.version}"
                with _open(f"{files}/{SUMS}") as answer:
                    sums = answer.read(100_000).decode("ascii", "replace")
                found = re.search(rf"^([0-9a-f]{{64}})[ *]+{re.escape(name)}\s*$", sums, re.M)
                if not found:
                    raise ValueError(f"The release has no {name} that can be verified")
                self.state, self._digest = "downloading", found.group(1)
                logger.info("Version %s is out, downloading it", self.version)
                self._file = self._download(f"{files}/{name}", name)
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
        folder = self._folder()
        target = folder / name
        if target.is_file() and _sha256(target) == self._digest:  # downloaded earlier, not installed yet
            return target
        part = folder / f"{self._digest[:12]}-{name}.part"
        for old in folder.glob("*.part"):  # of a version that is no longer the newest
            if old != part:
                old.unlink(missing_ok=True)
        size = part.stat().st_size if part.is_file() else 0
        try:
            answer = _open(url, start=size)
        except urllib.error.HTTPError as exc:
            if exc.code != 416 or not size:  # 416: there is nothing after what we have
                raise
            answer = None
        if answer is not None:
            with answer:
                more = size and getattr(answer, "status", 200) == 206
                size = size if more else 0
                with open(part, "ab" if more else "wb") as out:
                    while chunk := answer.read(1 << 18):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise ValueError("The file is too large")
                        out.write(chunk)
                        if self._stop.is_set():
                            raise InterruptedError("SortSense was closed; the download goes on next time")
        if _sha256(part) != self._digest:
            expected = getattr(answer, "length", None)
            if not expected:  # complete, and still wrong
                part.unlink(missing_ok=True)
            raise ValueError("The downloaded file is damaged or incomplete")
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
