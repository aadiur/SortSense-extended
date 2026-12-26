"""Updates: only newer, only verified, and never in the way when there is no internet."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import time

import pytest

import app.updates as updates
from app.config import settings
from app.updates import Updater, parse_version

FILE = b"a new installer"


@pytest.fixture
def github(monkeypatch):
    """A stand-in for GitHub: change .tag, .digest or .body to break it."""
    class Fake:
        tag, body, digest, asked = "v99.0.0", FILE, "sha256:" + hashlib.sha256(FILE).hexdigest(), []

        def open(self, url):
            self.asked.append(url)
            if url == updates.LATEST:
                return io.BytesIO(json.dumps({"tag_name": self.tag, "assets": [
                    {"name": name, "digest": self.digest, "browser_download_url": f"https://files/{name}"}
                    for name in updates.FILES.values()]}).encode())
            return io.BytesIO(self.body)

    fake = Fake()
    fake.asked = []
    monkeypatch.setattr(updates, "_open", fake.open)
    monkeypatch.setattr(updates.sys, "platform", "win32" if sys.platform == "win32" else "linux")
    return fake


def test_versions():
    assert parse_version("v1.10.0") > parse_version("1.9.9")
    assert parse_version("v1.2") is None and parse_version("latest") is None


def test_a_newer_release_is_downloaded_once(github):
    updater = Updater(installed=True)
    updater.check()
    assert (updater.state, updater.version) == ("ready", "99.0.0")
    assert updater._file.read_bytes() == FILE
    again = Updater(installed=True)
    again.check()
    assert again.state == "ready" and len([u for u in github.asked if u != updates.LATEST]) == 1


@pytest.mark.parametrize("tag", ["v0.0.1", f"v{updates.__version__}", "nightly"])
def test_nothing_else_is_installed(github, tag):
    github.tag = tag
    updater = Updater(installed=True)
    updater.check()
    assert updater.state == "idle" and github.asked == [updates.LATEST]


@pytest.mark.parametrize("change", [{"body": b"something else"}, {"digest": ""}, {"digest": "sha256:short"}])
def test_a_file_that_cannot_be_verified_is_refused(github, change):
    for name, value in change.items():
        setattr(github, name, value)
    updater = Updater(installed=True)
    updater.check()
    assert updater.state == "failed" and updater._file is None
    assert not list(settings.state_file.with_name("updates").glob("*")) if updater.version else True


def test_no_internet_is_not_an_error(monkeypatch):
    def offline(url):
        raise OSError("no network")
    monkeypatch.setattr(updates, "_open", offline)
    updater = Updater(installed=True)
    updater.check()
    assert updater.state == "failed"
    updater.finish()


def test_nothing_published_yet_is_not_a_failure(monkeypatch):
    def missing(url):
        raise updates.urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    monkeypatch.setattr(updates, "_open", missing)
    updater = Updater(installed=True)
    updater.check()
    assert updater.state == "idle" and updater.checked_at


def test_only_secure_addresses():
    with pytest.raises(ValueError):
        updates._open("http://example.com/file")


def test_off_means_no_request(github, monkeypatch):
    monkeypatch.setattr(updates, "FIRST_CHECK", 0.01)
    monkeypatch.setattr(settings, "auto_update", False)
    updater = Updater(installed=True)
    updater.start()
    time.sleep(0.3)
    assert github.asked == []
    updater.stop()


def test_the_switch_of_an_earlier_version_no_longer_counts():
    from app.config import Settings, settings_file
    settings_file().parent.mkdir(parents=True, exist_ok=True)
    settings_file().write_text('{"auto_update": false, "theme": "light"}', encoding="utf-8")
    loaded = Settings.load()
    assert loaded.auto_update is True and loaded.theme == "light"


def test_a_copy_of_the_source_never_updates_itself(github, monkeypatch):
    monkeypatch.setattr(updates, "FIRST_CHECK", 0.01)
    updater = Updater()
    updater.start()
    time.sleep(0.2)
    assert updater.installed is False and github.asked == []


class TestInstalling:
    @pytest.fixture
    def ready(self, github, monkeypatch):
        updater = Updater(installed=True)
        updater.check()
        updater.ran = []
        monkeypatch.setattr(updater, "_install_on_windows", lambda env: updater.ran.append("windows"))
        monkeypatch.setattr(updater, "_install_on_linux", lambda env: updater.ran.append("linux"))
        return updater

    @pytest.mark.parametrize("system, automatic, restart, runs", [
        ("win32", True, False, ["windows"]), ("win32", False, False, []), ("win32", False, True, ["windows"]),
        ("linux", True, False, []), ("linux", True, True, ["linux"])])
    def test_when(self, ready, monkeypatch, system, automatic, restart, runs):
        monkeypatch.setattr(updates.sys, "platform", system)
        monkeypatch.setattr(settings, "auto_update", automatic)
        ready.restart = restart
        ready.finish()
        assert ready.ran == runs

    def test_a_file_changed_after_the_download_is_not_run(self, ready):
        ready._file.write_bytes(b"swapped")
        ready.restart = True
        ready.finish()
        assert ready.ran == []


def test_the_screens(monkeypatch):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from app.api import app
    client = TestClient(app, base_url="http://127.0.0.1")
    app.state.updater = app.state.window = None
    assert client.get("/app/update").json()["installed"] is False
    assert client.post("/app/update/install").status_code == 409
    closed, updater = [], Updater(installed=True)
    updater.state = "ready"
    app.state.updater, app.state.window = updater, SimpleNamespace(destroy=lambda: closed.append(1))
    try:
        assert client.post("/app/update/install").status_code == 204
        time.sleep(0.7)
        assert closed == [1] and updater.restart is True
    finally:
        app.state.updater = app.state.window = None
    assert client.get("/app.js").headers["cache-control"] == "no-cache"
