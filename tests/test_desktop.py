"""The window's server, and the parts of the API that the screens rely on."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.desktop as desktop
from app.api import app
from app.config import Settings, settings
from app.engine import SortSenseEngine
from app.intent.models import OperationRecord
from app.overview import folder_label, summarize

INVOICE = "Tax Invoice\nInvoice Number: INV-9\nBill To: A Customer\nInvoice Date: 3 March 2026\nTotal Amount Due: 90\n"
LOCAL = "http://127.0.0.1"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """An engine on temporary folders, with the API in front of it."""
    downloads, sorted_dir = tmp_path / "Downloads", tmp_path / "Sorted"
    downloads.mkdir()
    sorted_dir.mkdir()
    monkeypatch.setenv("SORTSENSE_WATCHED_DIR", str(downloads))
    monkeypatch.setenv("SORTSENSE_FOLDER_ROOTS", str(sorted_dir))
    monkeypatch.setattr(settings, "sorted_base_dir", sorted_dir)
    engine = SortSenseEngine()
    app.state.engine, app.state.window, app.state.ready = engine, None, None
    client = TestClient(app, base_url=LOCAL)
    client.engine, client.downloads, client.sorted = engine, downloads, sorted_dir
    yield client
    engine.stop(timeout=2.0)
    app.state.engine = None


def settle(client, timeout=30.0):
    deadline = time.monotonic() + timeout
    while client.get("/status").json()["busy"]:
        assert time.monotonic() < deadline, "The engine did not finish"
        time.sleep(0.05)


def add(client, name, text):
    path = client.downloads / name
    path.write_text(text, encoding="utf-8")
    return path


class TestKey:
    @pytest.fixture
    def client(self, world):
        return TestClient(desktop.KeyRequired(app, "right"), base_url=LOCAL)

    def test_nothing_is_served_without_the_key(self, client):
        for path in ("/", "/app.js", "/status", "/?key=wrong", "/status?key=right", "/docs"):
            assert client.get(path).status_code == 403, path
        assert client.post("/organize-existing").status_code == 403
        assert client.get("/status", headers={"X-SortSense-Key": "wröng".encode()}).status_code == 403

    def test_the_first_page_exchanges_the_key_for_a_cookie(self, client):
        first = client.get("/?key=right", follow_redirects=False)
        assert (first.status_code, first.headers["location"]) == (303, "/")
        assert "HttpOnly" in first.headers["set-cookie"] and "samesite=strict" in first.headers["set-cookie"].lower()
        assert client.get("/").status_code == 200
        assert client.get("/status").status_code == 200

    def test_a_second_start_uses_the_header(self, client):
        assert client.get("/status", headers={"X-SortSense-Key": "right"}).status_code == 200

    def test_other_websites_stay_out(self, world):
        assert world.get("/status", headers={"Origin": "https://example.com"}).status_code == 403


class TestScreens:
    def test_everything_the_page_needs_is_local(self, world):
        import re
        page = world.get("/").text
        for path in re.findall(r'(?:src|href)="([^"#]+)"', page):
            assert "://" not in path
            assert world.get("/" + path).status_code == 200, path
        styles = world.get("/style.css").text
        for path in re.findall(r"url\((fonts/[^)]+)\)", styles):
            assert world.get("/" + path).status_code == 200, path
        assert "default-src 'self'" in page

    def test_dark_is_the_default_theme(self, world, monkeypatch):
        monkeypatch.delenv("SORTSENSE_THEME", raising=False)
        assert Settings().theme == "dark"
        assert world.patch("/settings", json={"theme": "light"}).json()["theme"] == "light"
        assert '"light"' in world.get("/app/theme.js").text
        assert world.patch("/settings", json={"theme": "pink"}).status_code == 422

    def test_a_new_look_does_not_restart_watching(self, world):
        world.engine.start()
        watcher = world.engine._observer if hasattr(world.engine, "_observer") else None
        world.patch("/settings", json={"theme": "system"})
        assert world.engine.running
        if watcher is not None:
            assert world.engine._observer is watcher

    def test_a_folder_that_does_not_exist_is_not_watched(self, world):
        current = world.get("/settings").json()["watch_dirs"]
        answer = world.patch("/settings", json={"watch_dirs": [*current, str(world.sorted / "nowhere")]})
        assert answer.status_code == 422 and "nowhere" in answer.json()["detail"]
        assert world.get("/settings").json()["watch_dirs"] == current

    def test_the_welcome_page_is_shown_once(self, world):
        assert world.get("/app/state").json()["first_run"] is True
        world.post("/app/welcomed")
        assert world.get("/app/state").json()["first_run"] is False

    def test_folders_cannot_be_chosen_without_a_window(self, world):
        assert world.get("/app/state").json()["can_browse"] is False
        assert world.post("/app/choose-folder").status_code == 409

    def test_only_folders_of_known_moves_can_be_opened(self, world):
        assert world.post("/app/open-folder", json={"operation_id": "/etc"}).status_code == 404


class TestOverview:
    def test_counts_by_local_day_and_who_decided(self):
        now = datetime.now(timezone.utc)
        today = now.astimezone().date()

        def record(days, status="success", by_user=None, folder="Bills"):
            return OperationRecord(original_path="/d/a.txt", destination_path=str(Path("/s") / folder / "a.txt"),
                                   status=status, by_user=by_user, timestamp=(now - timedelta(days=days)).isoformat())

        result = summarize([record(0, by_user=False), record(0, by_user=True), record(2, folder="Health"),
                            record(1, "undone"), record(0, "failed"), record(9)], today)
        assert [d["count"] for d in result["days"]] == [0, 0, 0, 0, 1, 0, 2]
        assert (result["filed"], result["undone"], result["automatic"], result["by_user"]) == (3, 1, 1, 1)
        assert [(f["name"], f["count"]) for f in result["folders"]] == [("Bills", 2), ("Health", 1)]

    def test_a_year_folder_is_named_with_its_parent(self):
        assert folder_label(Path("/s/Bills/2026")) == "Bills 2026"
        assert folder_label(Path("/s/Bills")) == "Bills"


class TestSortingFromTheScreen:
    def test_preview_moves_nothing_then_sorting_does(self, world):
        source = add(world, "scan1.txt", INVOICE)
        shown = world.post("/preview").json()
        assert [f["original_name"] for f in shown["files"]] == ["scan1.txt"]
        assert source.exists() and not world.get("/review").json() and not world.get("/history").json()

        assert world.post("/organize-existing?only_untouched=true").json() == {"queued": 1}
        settle(world)
        [move] = world.get("/history").json()
        assert not source.exists()
        assert move["by_user"] is False and "Invoice" in move["reason"]
        assert move["folder"] == shown["files"][0]["folder"]

        assert world.post(f"/history/{move['operation_id']}/undo").status_code == 200
        assert source.exists()
        [move] = world.get("/history").json()
        assert move["status"] == "undone" and move["reason"], "Undo must keep what is known about the move"
        assert world.get("/overview").json()["untouched"] == 0, "Undone files are left alone"

    def test_files_already_looked_at_are_not_offered_again(self, world):
        path = add(world, "blob.txt", "zzz qqq")
        assert world.get("/overview").json()["untouched"] == 1
        world.post("/organize-existing?only_untouched=true")
        settle(world)
        [waiting] = world.get("/review").json()
        world.post(f"/review/{waiting['id']}/reject")
        assert world.get("/overview").json()["untouched"] == 0
        path.write_text(INVOICE, encoding="utf-8")
        assert world.get("/overview").json()["untouched"] == 1, "A changed file is a new one"

    def test_sorting_works_while_watching_is_paused(self, world):
        world.post("/watch/start")
        world.post("/watch/stop")
        add(world, "scan2.txt", INVOICE)
        world.post("/organize-existing?only_untouched=true")
        settle(world)
        assert len(world.get("/history").json()) == 1

    def test_leaving_a_file_can_be_taken_back(self, world):
        add(world, "blob.txt", "zzz qqq")
        world.post("/organize-existing")
        settle(world)
        [waiting] = world.get("/review").json()
        world.post(f"/review/{waiting['id']}/reject")
        assert not world.get("/review").json()
        assert world.post(f"/review/{waiting['id']}/reopen").status_code == 200
        assert len(world.get("/review").json()) == 1

        target = world.sorted / "Misc"
        done = world.post(f"/review/{waiting['id']}/approve", json={"name": "blob.txt", "destination": str(target)})
        assert done.status_code == 200 and (target / "blob.txt").exists()
        assert world.get("/history").json()[0]["by_user"] is True
        assert world.post(f"/review/{waiting['id']}/reopen").status_code in (404, 409)
        assert "Misc" in [f["name"] for f in world.get("/folders").json()]

    def test_revision_changes_only_with_the_data(self, world):
        first = world.get("/status").json()["revision"]
        assert world.get("/status").json()["revision"] == first
        world.post("/rules", json={"instruction": "Move all invoices into Bills"})
        assert world.get("/status").json()["revision"] != first


class TestRuleOrder:
    def rules(self, world):
        ids = [world.post("/rules", json={"instruction": f"Move all invoices into {n}"}).json()["id"]
               for n in ("First", "Second")]
        return ids

    def folder_for(self, world):
        add(world, "scan.txt", INVOICE)
        [found] = world.post("/preview").json()["files"]
        return found["folder"], found["needs_review"]

    def test_equal_rules_ask_and_ordered_rules_do_not(self, world):
        first, second = self.rules(world)
        assert self.folder_for(world)[1] is True, "Until the user orders them, the rules conflict"
        assert [r["id"] for r in world.put("/rules/order", json={"ids": [second, first]}).json()] == [second, first]
        assert self.folder_for(world) == ("Second", False)
        world.put("/rules/order", json={"ids": [first, second]})
        assert self.folder_for(world) == ("First", False)

    def test_a_new_rule_goes_below_the_ordered_ones(self, world):
        ids = self.rules(world)
        world.put("/rules/order", json={"ids": ids})
        third = world.post("/rules", json={"instruction": "Move all invoices into Third"}).json()["id"]
        assert [r["id"] for r in world.get("/rules").json()] == [*ids, third]

    def test_a_list_that_is_out_of_date_is_refused(self, world):
        ids = self.rules(world)
        assert world.put("/rules/order", json={"ids": [*ids, "gone"]}).status_code == 409
        assert world.put("/rules/order", json={"ids": [ids[0], ids[0]]}).status_code == 409

    def test_a_deleted_rule_comes_back_in_its_place(self, world):
        first, second = self.rules(world)
        world.delete(f"/rules/{first}")
        assert world.post(f"/rules/{first}/restore").status_code == 200
        assert [r["id"] for r in world.get("/rules").json()] == [first, second]
        assert world.post(f"/rules/{first}/restore").status_code == 404


class TestWindow:
    @pytest.mark.parametrize("system, kind", [("win32", ".ico"), ("linux", ".png")])
    def test_the_icon_is_one_the_system_accepts(self, monkeypatch, system, kind):
        from types import SimpleNamespace
        started = {}

        class Event:
            def __iadd__(self, handler):
                return self

        window = SimpleNamespace(events=SimpleNamespace(minimized=Event(), restored=Event(), maximized=Event()))
        fake = SimpleNamespace(create_window=lambda *a, **k: window, start=lambda *a, **k: started.update(k))
        monkeypatch.setitem(__import__("sys").modules, "webview", fake)
        monkeypatch.setattr(desktop, "_prepare_web_view", lambda: "none")
        monkeypatch.setattr(desktop.sys, "platform", system)
        desktop.open_window(SimpleNamespace(url="http://127.0.0.1", app=SimpleNamespace(state=SimpleNamespace())))
        assert started["icon"].endswith(kind) and Path(started["icon"]).is_file()

    def test_run_starts_and_stops_cleanly(self, world, monkeypatch):
        """The whole launch, with a stand-in for the window itself."""
        import urllib.request
        seen = {}

        def window(server, on_start=None):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor())
            seen["page"] = opener.open(server.url, timeout=5).read().decode()
            seen["session"] = desktop._session_file().exists()
            seen["shown"] = desktop._show_running_copy()

        monkeypatch.setattr(desktop, "open_window", window)
        monkeypatch.setattr(desktop, "setup_logging", lambda: None)
        assert desktop.run() == 0
        assert "<title>SortSense</title>" in seen["page"]
        assert seen["session"] and seen["shown"]
        assert not desktop._session_file().exists()
        assert not desktop._show_running_copy()

    def test_a_second_copy_shows_the_first(self, world, monkeypatch):
        asked = []
        monkeypatch.setattr(desktop, "setup_logging", lambda: None)
        monkeypatch.setattr(desktop, "acquire", lambda: False)
        monkeypatch.setattr(desktop, "_show_running_copy", lambda: asked.append(1) or True)
        assert desktop.run() == 0 and asked == [1]

    def test_no_web_view_falls_back_to_the_browser(self, world, monkeypatch):
        used = []

        def broken(server, on_start=None):
            raise RuntimeError("no web view")

        monkeypatch.setattr(desktop, "setup_logging", lambda: None)
        monkeypatch.setattr(desktop, "open_window", broken)
        monkeypatch.setattr(desktop, "_use_browser", lambda server: used.append(server.url))
        assert desktop.run() == 0 and len(used) == 1

    @pytest.fixture(autouse=True)
    def free_lock(self):
        from app.instance import release
        yield
        release()
