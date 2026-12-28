"""Some 230 ordinary downloads: nothing may be left over, and nearly all must land where a person would put them."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.engine import SortSenseEngine
from app.events import FileEvent
from app.folder_index import FolderIndex
from app.intent.executor import HistoryManager
from app.intent.rule_manager import RuleManager
from app.naming import says_enough
from app.pipeline import process_file
from app.proposals import EXECUTED


def rows():
    for line in Path(__file__).with_name("everyday_files.txt").read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            folders, name, text = line.split("|", 2)
            yield folders.split(","), name, text.replace("~", "\n")


def test_nearly_all_go_where_a_person_would_put_them(tmp_path):
    wrong, renamed, poor, total = [], 0, 0, 0
    for number, (folders, name, text) in enumerate(rows()):
        folder = tmp_path / str(number)
        folder.mkdir()
        sheet = name.endswith((".xlsx", ".csv"))
        path = folder / (Path(name).stem + (".csv" if sheet else ".txt"))
        path.write_text(text.replace(";", ",") if sheet else text, encoding="utf-8")
        proposal = process_file(path, base_dir=tmp_path / "S", wait=False)
        total += 1
        assert proposal.destination_dir is not None and not proposal.needs_review, name
        if proposal.destination_dir.name not in folders:
            wrong.append((name, proposal.destination_dir.name))
        poor += not sheet and not says_enough(name)
        renamed += proposal.renamed
    assert total > 200 and len(wrong) <= 0.06 * total, wrong
    assert renamed >= 0.90 * poor


@pytest.fixture
def engine(tmp_path):
    (tmp_path / "Downloads").mkdir()
    engine = SortSenseEngine(
        rule_manager=RuleManager(tmp_path / "rules.json"), history_manager=HistoryManager(tmp_path / "history.json"),
        base_dir=tmp_path / "Sorted", watch_dirs=[tmp_path / "Downloads"], folder_roots=[], state_file=tmp_path / "state.json")
    yield engine
    engine.stop()


@pytest.mark.parametrize("name, folder", [
    ("IMG_1.HEIC", "Pictures"), ("clip.mp4", "Videos"), ("song.mp3", "Music"), ("project.zip", "Archives"),
    ("Setup.exe", "Installers"), ("main.py", "Code"), ("dune.epub", "Books")])
def test_other_files_go_by_their_kind_and_keep_their_name(engine, tmp_path, name, folder):
    (tmp_path / "Downloads" / name).write_bytes(b"\0\1\2")
    proposal = engine.process(tmp_path / "Downloads" / name, wait=False)
    assert proposal.status == EXECUTED and proposal.executed_path == tmp_path / "Sorted" / folder / name


def test_a_saved_web_page_stays_with_its_folder(engine, tmp_path):
    (tmp_path / "Downloads" / "Article_files").mkdir()
    (tmp_path / "Downloads" / "Article.html").write_text("<p>x</p>")
    assert engine.process(tmp_path / "Downloads" / "Article.html", wait=False) is None


def test_a_program_that_just_arrived_can_still_be_opened(engine, tmp_path, monkeypatch):
    setup = tmp_path / "Downloads" / "Setup.exe"
    setup.write_bytes(b"MZ")
    submitted = []
    monkeypatch.setattr(engine, "submit", submitted.append)
    engine._handle_event(FileEvent(path=setup, event_type="created"))
    assert engine.process(setup, wait=False) is None and setup.exists()
    assert engine.untouched_files() == [setup]
    assert engine.organize_existing() == 1 and engine.process(setup, wait=False).status == EXECUTED


@pytest.mark.parametrize("name, enough", [
    ("Garden redesign plan.pdf", True), ("Quantum computing basics.pdf", True), ("CAS_nov26.pdf", False),
    ("HT_23CSE114.pdf", False), ("scan 003.pdf", False), ("TNEB_8829102.pdf", False)])
def test_names_that_say_enough_are_kept(name, enough):
    assert says_enough(name) is enough


@pytest.mark.parametrize("folder, text", [
    ("Medical Records", "Echocardiography Report\nPatient: Lakshmi R\nLV ejection fraction 60%\nCardiologist"),
    ("Travel", "IndiGo\nBoarding Pass\nFlight 6E 721 Gate 4 Seat 14C")])
def test_a_folder_the_user_already_has_is_used(tmp_path, folder, text):
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "Documents" / folder).mkdir(parents=True)
    path = tmp_path / "Downloads" / "x1.txt"
    path.write_text(text, encoding="utf-8")
    index = FolderIndex([tmp_path / "Documents"], base_dir=tmp_path / "Documents" / "Sorted")
    proposal = process_file(path, base_dir=tmp_path / "Documents" / "Sorted", wait=False, folder_index=index)
    assert proposal.destination_dir == tmp_path / "Documents" / folder


def test_a_photographed_page_is_a_document_and_a_screenshot_is_a_picture(monkeypatch, tmp_path):
    import app.pipeline as pipeline
    page = "Kitchen repair quotation for the flat with tiles, paint, plumbing and labour charges until Friday evening"
    for name, expected in (("IMG_2.jpg", True), ("Screenshot 2026-12-02.png", False)):
        document = SimpleNamespace(text=page, file_name=name)
        assert pipeline._is_document_photo(document, 0.5) is expected
        assert pipeline._is_document_photo(document, 0.3) is False
