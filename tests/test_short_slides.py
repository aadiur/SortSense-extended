"""Decks with a title and ten words, screenshots instead of text, old formats, and files that are in use."""
from __future__ import annotations

import io
import os
import time
import zipfile
from pathlib import Path

import pytest

import app.engine as engine_module
from app.engine import SortSenseEngine
from app.intent import executor
from app.intent.executor import HistoryManager
from app.intent.rule_manager import RuleManager
from app.memory import FiledMemory, key_words
from app.ocr import ocr_available
from app.office import read_office
from app.proposals import EXECUTED

A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def deck(path: Path, text: str, pictures: tuple[bytes, ...] = ()) -> Path:
    body = "".join(f"<a:p><a:r><a:t>{ln.replace('&', '&amp;').replace('<', '&lt;')}</a:t></a:r></a:p>" for ln in text.splitlines())
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ppt/slides/slide1.xml", f"<s {A}>{body}</s>")
        for i, data in enumerate(pictures):
            z.writestr(f"ppt/media/image{i}.png", data)
    return path


@pytest.fixture
def engine(tmp_path):
    (tmp_path / "Downloads").mkdir()
    engine = SortSenseEngine(
        rule_manager=RuleManager(tmp_path / "rules.json"), history_manager=HistoryManager(tmp_path / "history.json"),
        base_dir=tmp_path / "Sorted", watch_dirs=[tmp_path / "Downloads"], folder_roots=[], state_file=tmp_path / "state.json")
    yield engine
    engine.stop()


def finish(engine, seconds=40):
    until = time.time() + seconds
    while engine.busy and time.time() < until:
        time.sleep(0.05)
    assert not engine.busy


LDUR = "LDUR and STUR\nLDUR X9, [X22, #64]\nLoad register from memory address"


@pytest.mark.parametrize("name, text", [("LDUR (1).pptx", LDUR), ("LSL (1).pptx", "LSL\nLSL X11, X19, #4\nX19 = 9, result is 144")])
def test_a_short_slide_about_a_known_term(engine, tmp_path, name, text):
    proposal = engine.process(deck(tmp_path / "Downloads" / name, text), wait=False)
    assert proposal.executed_path == tmp_path / "Sorted" / "Education" / proposal.proposed_name


def test_a_postal_address_is_still_personal(engine, tmp_path):
    path = tmp_path / "Downloads" / "x.txt"
    path.write_text("My new address\nFlat 4B, Lake View\nCall me when you reach the second gate and ring the bell")
    assert engine.process(path, wait=False).destination_dir.name == "Personal"


def test_a_folder_full_of_short_slides(engine, tmp_path):
    wrong, expected = [], {}
    for line in Path(__file__).with_name("short_slides.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        folders, name, text = line.split("|", 2)
        name = Path(name).stem + ".pptx"
        if name in expected:
            name = f"b{name}"
        expected[name] = folders.split(",")
        deck(tmp_path / "Downloads" / name, text.replace("~", "\n"))
    engine.organize_existing()
    finish(engine)
    moved = {Path(r.original_path).name: Path(r.destination_path).parent.name for r in engine.history.get_history()}
    assert set(moved) == set(expected)
    wrong = [(n, f) for n, f in moved.items() if f not in expected[n]]
    assert len(expected) > 60 and len(wrong) <= 0.1 * len(expected), wrong


def test_an_unclear_file_joins_the_one_with_the_same_words(engine, tmp_path):
    big = "Lecture notes\nSyllabus of the course\nCorundum beryl tourmaline\nRefractometer and pleochroism"
    engine.process(deck(tmp_path / "Downloads" / "Lecture 4 Gemmology notes.pptx", big), wait=False)
    small = engine.process(deck(tmp_path / "Downloads" / "PLC.pptx", "Pleochroism\nTourmaline\nCorundum"), wait=False)
    assert small.destination_dir.name == "Education" and "same words" in " ".join(small.evidence)


def test_memory_forgets_what_the_user_moved_and_ignores_little_overlap(tmp_path):
    memory, file = FiledMemory(tmp_path / "memory.json"), tmp_path / "a.pdf"
    file.write_text("x")
    memory.learn(file, key_words("corundum beryl tourmaline refractometer"))
    memory.save()
    memory = FiledMemory(tmp_path / "memory.json")
    assert memory.closest(key_words("beryl corundum tourmaline")) == file
    assert memory.closest(key_words("beryl corundum tourmaline rent water electricity gas")) is None
    file.unlink()
    assert memory.closest(key_words("beryl corundum tourmaline")) is None


def test_the_habit_needs_three_files_and_a_clear_majority(tmp_path):
    memory, seen = FiledMemory(None), []
    for i, folder in enumerate(("Education", "Education", "Work", "Education", "Work", "Work")):
        (tmp_path / folder).mkdir(exist_ok=True)
        path = tmp_path / folder / f"{i}.pptx"
        path.write_text("x")
        memory.learn(path, ("one", "two", "three"))
        usual = memory.usual_folder((".pptx",))
        seen.append(usual.name if usual else None)
    assert seen == [None, None, None, "Education", "Education", None]


@pytest.mark.skipif(not ocr_available(), reason="needs tesserocr")
def test_a_deck_of_screenshots_is_read(engine, tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (1500, 500), "white")
    ImageDraw.Draw(image).multiline_text((40, 40), "Instruction pipelining in the processor\nThe register file is read first\n"
                                         "The ALU computes the memory address", fill="black", font=ImageFont.load_default(44), spacing=20)
    noise = io.BytesIO()
    image.save(noise, "PNG")
    proposal = engine.process(deck(tmp_path / "Downloads" / "EX3.pptx", "EX3", (noise.getvalue(),)), wait=False)
    assert proposal.destination_dir.name == "Education"


def test_old_word_and_powerpoint_files(tmp_path):
    word = tmp_path / "a.doc"
    word.write_bytes(OLE + b"\xff" * 900 + "TAX INVOICE\rInvoice Number: INV-77\rTotal Amount Due: 90\r".encode("utf-16-le") + b"\0" * 64 + b"Times New Roman")
    assert read_office(word)[0].splitlines() == ["TAX INVOICE", "Invoice Number: INV-77", "Total Amount Due: 90"]
    text = "Deadlock and semaphores"
    slides = tmp_path / "a.ppt"
    slides.write_bytes(OLE + b"\0" * 64 + b"\x00\x00\xa8\x0f" + len(text).to_bytes(4, "little") + text.encode()
                       + b"\x00\x00\xa0\x0f" + (2 * len(text)).to_bytes(4, "little") + text.encode("utf-16-le"))
    assert read_office(slides)[0].splitlines() == [text, text]


def test_a_file_in_use_is_moved_when_it_is_free(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(engine_module, "TRY_AGAIN", (0.2,) * 5)
    real, tries = os.replace, []

    def replace(src, target):
        if Path(src).name == "7012.txt" and len(tries) < 2:
            tries.append(1)
            raise PermissionError(13, "in use")
        return real(src, target)
    monkeypatch.setattr(executor, "_replace", replace)
    path = tmp_path / "Downloads" / "7012.txt"
    path.write_text("Electronic Reservation Slip\nPNR 7012807890\nDate of journey 31-12-2026\nPassenger A")
    engine.start()
    engine.submit(path)
    until = time.time() + 15
    while path.exists() and time.time() < until:
        time.sleep(0.05)
    finish(engine)
    [record] = [r for r in engine.history.get_history() if r.original_path == str(path)]
    assert len(tries) == 2 and record.status == "success"
    assert [p.status for p in engine.proposals.items()] == [EXECUTED]


def test_only_the_copy_number_goes(engine, tmp_path):
    text = "ARM architecture\nInstruction set and registers\nPipelining of the ARM processor"
    proposal = engine.process(deck(tmp_path / "Downloads" / "3. ARM architecture_part 2 (3).pptx", text), wait=False)
    assert proposal.executed_path.name == "3. ARM architecture_part 2.pptx"


def test_files_moved_by_an_older_version_count_too(engine, tmp_path):
    text = "Lecture notes\nSyllabus of the course\nCorundum beryl tourmaline"
    engine.process(deck(tmp_path / "Downloads" / "Gemmology lecture.pptx", text), wait=False)
    engine.memory = engine.proposals.memory = FiledMemory(tmp_path / "memory.json")  # as after an update
    engine.start()
    words, until = key_words("corundum beryl tourmaline"), time.time() + 10
    while engine.memory.closest(words) is None and time.time() < until:
        time.sleep(0.05)
    assert engine.memory.closest(words).parent.name == "Education"
