"""Files are filed, not queued: exam papers, slides without text, copies, and what really has no clue."""
from __future__ import annotations

import json
import time

import pytest

from app.config import Settings, settings, settings_file
from app.engine import SortSenseEngine
from app.intent.executor import HistoryManager
from app.intent.rule_manager import RuleManager
from app.naming import tidy_filename
from app.proposals import EXECUTED, PENDING


def exam(course="23MAT206 Optimization Techniques", kind="B.Tech Mid-Term Examinations – August 2025"):
    return (f"Page 1 of 2\nRoll No.: _ _ _ _\nNorthfield University, City Campus\n{kind}\nThird Semester\n"
            f"Computer Science and Engineering\n{course}\nDuration: Two hours Maximum: 50 Marks\nCO Course Outcomes\n"
            "CO01 Understand the methods\nAnswer all questions\n1) Find the value of the function. [5]\n")


UNCLEAR = "zxqv lorem\nblorp wixxle fnarq\n"


@pytest.fixture
def desk(tmp_path):
    class Desk:
        downloads, sorted = tmp_path / "Downloads", tmp_path / "Sorted"

        def __init__(self):
            self.downloads.mkdir()
            self.engine = SortSenseEngine(
                rule_manager=RuleManager(tmp_path / "rules.json"), history_manager=HistoryManager(tmp_path / "history.json"),
                base_dir=self.sorted, watch_dirs=[self.downloads], folder_roots=[], state_file=tmp_path / "state.json")

        def run(self, name, text):
            (self.downloads / name).write_text(text, encoding="utf-8")
            return self.engine.process(self.downloads / name, wait=False)

        def where(self, proposal):
            assert proposal.status == EXECUTED, proposal.warnings
            return proposal.executed_path.relative_to(self.sorted).as_posix()

    d = Desk()
    yield d
    d.engine.stop()


@pytest.mark.parametrize("text, name", [
    (exam(), "Optimization_Techniques_Mid_Term_August_2025"),
    (exam("23CSE205 Digital Electronics", "B.Tech. Degree Examinations – October 2025"), "Digital_Electronics_End_Semester_October_2025"),
    (exam("23EEE104 Introduction to Electrical and Electronics Engineering", "End Semester Examination April 2024"),
     "Electrical_and_Electronics_Engineering_End_Semester_April_2024"),
    ("Northfield University\nComputer Science\n23CSE202 - Database Management Systems\nEvaluation – 3 (SET-1)\n"
     "Create a Java program that connects to a MySQL database.\n", "Database_Management_Systems_Evaluation_3_Set_1_2025"),
])
def test_exam_papers_are_named_and_filed(desk, text, name):
    assert desk.where(desk.run("23XYZ_IIISem End_Odd 2025 (1).txt", text)) == f"Education/{name}.txt"


def test_the_users_own_folders_come_first(desk):
    for folder in ("Education", "examples", "Mathematics", "Optimization", "Research"):
        (desk.sorted / folder).mkdir(parents=True)
    assert desk.where(desk.run("a.txt", exam())).startswith("Optimization/")
    assert desk.where(desk.run("b.txt", exam("23MAT117 Linear Algebra"))).startswith("Mathematics/")
    assert desk.where(desk.run("c.txt", exam("23CSE205 Digital Electronics"))).startswith("Education/")


def test_wider_subject_when_the_course_has_no_folder(desk):
    (desk.sorted / "Mathematics").mkdir(parents=True)
    assert desk.where(desk.run("a.txt", exam())).startswith("Mathematics/")


@pytest.mark.parametrize("name", ["01-Functions of several variables (3).txt", "Unit 3 trees.txt", "23CSE205_IIISem End_Odd 2025.txt",
                                  "Computer Networks.txt"])
def test_files_without_text_go_by_their_name(desk, name):
    assert desk.where(desk.run(name, "")).startswith("Education/")


def test_copies_lose_the_number_the_browser_added(desk):
    assert desk.where(desk.run("01-Functions of several variables (3).txt", "")) == "Education/01-Functions of several variables.txt"
    assert tidy_filename("Plan - Copy (2).pdf") == "Plan.pdf" and tidy_filename("Bill (flat 2).pdf") == "Bill (flat 2).pdf"


def test_a_similar_name_shows_the_way(desk):
    (desk.sorted / "Garden").mkdir(parents=True)
    (desk.sorted / "Garden" / "greenhouse watering plan march.txt").write_text("x")
    assert desk.where(desk.run("greenhouse watering plan april.txt", UNCLEAR)).startswith("Garden/")


def test_only_files_without_any_clue_wait(desk):
    proposal = desk.run("qwrtz.txt", UNCLEAR)
    assert proposal.status == PENDING and proposal.destination_dir is None


def test_a_new_rule_is_applied_to_the_waiting_files(desk):
    desk.engine.start()
    (desk.downloads / "blorp list.txt").write_text(UNCLEAR, encoding="utf-8")
    deadline = time.monotonic() + 10
    while not desk.engine.proposals.items(PENDING) and time.monotonic() < deadline:
        time.sleep(0.05)
    rule, question = desk.engine.add_instruction("Put files about blorp into Blorps")
    assert rule, question
    while not (desk.sorted / "Blorps").exists() and time.monotonic() < deadline + 10:
        time.sleep(0.05)
    assert list((desk.sorted / "Blorps").iterdir()) and not desk.engine.proposals.items(PENDING)


def test_exam_rule_also_names_the_paper(desk):
    assert desk.engine.add_instruction("university exam papers shd go to folder exams")[0]
    assert desk.where(desk.run("23MAT206_III Sem.txt", exam())) == "exams/Optimization_Techniques_Mid_Term_August_2025.txt"


def test_a_limit_from_the_old_scale_is_forgotten():
    settings_file().parent.mkdir(parents=True, exist_ok=True)
    settings_file().write_text('{"confidence_threshold": 0.85, "theme": "light"}', encoding="utf-8")
    loaded = Settings.load()
    assert (loaded.confidence_threshold, loaded.theme) == (0.35, "light")
    before = settings.confidence_threshold
    try:
        settings.save(confidence_threshold=0.6)
        assert json.loads(settings_file().read_text())["confidence_threshold"] == 0.6 == Settings.load().confidence_threshold
    finally:
        settings.confidence_threshold = before
