"""
What a file says about study: the course, the kind of exam, and everyday words that give away
what a document is about when nothing more precise does. Offline, no LLM.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.extraction import extract_document_date, find_year

if TYPE_CHECKING:
    from app.document import NormalizedDocument

# '23MAT206 Optimization Techniques', 'CS 301: Operating Systems', '23CSE202 - Database Management Systems'
_COURSE = re.compile(r"^\W*(?:course\s*(?:code|name|title)?\s*[:\-–]\s*)?((?:\d{2})?([A-Z]{2,4})[ -]?\d{3,4}[A-Z]?)\b"
                     r"[\s:\-–|,()]*([A-Za-z][A-Za-z&,\-() ]{3,80})$")
_LONG_CODE = re.compile(r"\d{2}[A-Z]{2,4}\d{3}")
_CODE_SUBJECTS = {"MAT": "Mathematics", "MA": "Mathematics", "PHY": "Physics", "PH": "Physics", "CHY": "Chemistry",
                  "CHE": "Chemistry", "CHM": "Chemistry"}

_NUMBER = r"\s*[-–:]?\s*(\d|i{1,3}|iv|v)\b"
_KINDS = [(label, re.compile(pattern, re.I)) for label, pattern in (
    ("Mid Term", r"\bmid[\s_-]*(?:term|sem(?:ester)?)\b"),
    ("Supplementary Exam", r"\bsupplementary\b.{0,20}\bexam|\bexam\w*\b.{0,20}\bsupplementary\b"),
    ("Periodical Test", r"\bperiodical(?:\s+test)?" + _NUMBER),
    ("Evaluation", r"\bevaluation" + _NUMBER),
    ("Quiz", r"\bquiz" + _NUMBER),
    ("Internal", r"\binternal(?:\s+(?:assessment|exam\w*|test))?" + _NUMBER),
    ("End Semester", r"\bend[\s_-]*sem(?:ester)?\b|\bsem(?:ester)?[\s_-]*end\b|\bdegree\s+examinations?\b|"
                     r"\bsemester\s+examinations?\b|\bfinal\s+exam(?:ination)?s?\b"),
    ("Question Paper", r"\bquestion\s+paper\b|\b(?:model|sample|test)\s+paper\b"),
)]
_EXAM_FIELDS = re.compile(r"\broll\s*no|\bmax(?:imum)?\.?\s*(?:marks)?\s*:|\bmarks\b|\banswer\s+(?:all|any)\b|\bset\s*[-–]?\s*\w\b", re.I)
_SET = re.compile(r"\bset\s*[-–:]?\s*(\d|[A-E])\b", re.I)

# Course material by its file name alone: 'Unit 3', '01-...', 'IIISem', 'Lecture 4', 'Lab manual'
_STUDY_NAME = re.compile(
    r"\b(?:unit|chapter|chap|ch|module|mod|lecture|lec|lesson|tutorial|tut|week)\s*\d|\b\d{2}[a-z]{3}\d{3}\b|"
    r"\b(?:[ivx]+|\d(?:st|nd|rd|th)?)\s*sem(?:ester)?\b|\b(?:lecture|tutorial|syllabus|lab|question|questions|exam|exams|quiz|pyq|"
    r"midterm|notes|assignment|homework|worksheet|textbook|course|semester|theorem|solutions?|slides|cheat ?sheet)\b", re.I)

_CUES: dict[str, tuple[str, frozenset[str]]] = {area: (kind, frozenset(words.split())) for area, kind, words in (
    ("Education", "Study Material",
     "question questions marks answer answers student students course semester university college exam examination lecture "
     "chapter unit module syllabus theorem proof lemma definition example examples exercise exercises problem problems solution "
     "solve explain derive calculate compute algorithm program output input function equation formula diagram theory concept "
     "concepts learning tutorial assignment experiment laboratory faculty professor department engineering textbook quiz"),
    ("Finance", "Financial Document",
     "amount payment paid total balance account bank tax gst price cost rupees inr usd debit credit transaction invoice bill "
     "refund budget expense expenses income loan interest emi upi"),
    ("Employment", "Work Document",
     "client project deliverable deliverables stakeholder stakeholders milestone milestones roadmap team manager employee "
     "company business meeting proposal scope timeline deadline sprint requirements strategy marketing sales quarter revenue hr"),
)}


@dataclass(frozen=True)
class Course:
    code: str
    title: str
    subject: str | None      # the broad subject its code stands for


def _tidy(title: str) -> str:
    title = re.sub(r"\([^)]*\)", " ", title)
    title = re.sub(r"^\s*(?:an?\s+)?introduction\s+to\s+", "", title, flags=re.I)
    words = " ".join(title.split()).strip(" -,&()")
    return words.title() if words.isupper() and len(words) > 5 else words


def find_course(text: str) -> Course | None:
    """The course named near the top of a paper or handout."""
    lines = [ln.strip() for ln in text[:3000].splitlines() if ln.strip()][:25]
    head = "\n".join(lines)
    exam = bool(_kind(head))
    for line in lines:
        m = _COURSE.match(line)
        if not m or not (_LONG_CODE.fullmatch(m.group(1)) or exam):
            continue
        title = _tidy(m.group(3))
        if len(title) >= 3 and len(title.split()) <= 9:
            return Course(m.group(1), title, _CODE_SUBJECTS.get(m.group(2)))
    return None


def _kind(text: str) -> str | None:
    for label, pattern in _KINDS:
        if m := pattern.search(text):
            number = m.group(1).upper() if pattern.groups and m.group(1) else ""
            return f"{label} {number}".strip()
    return None


def exam_kind(text: str, filename: str) -> str | None:
    """'Mid Term', 'End Semester', 'Evaluation 3'..., or None when this is not an exam paper."""
    head = "\n".join([ln for ln in text[:3000].splitlines() if ln.strip()][:16])
    if head:
        kind = _kind(head)
        return kind if kind and (_EXAM_FIELDS.search(text[:3000]) or find_course(text)) else None
    return _kind(_spaced(filename))


def exam_title(document: "NormalizedDocument") -> str | None:
    """'Optimization Techniques Mid Term August 2025': says more than any name such a file arrives with."""
    course = find_course(document.text)
    kind = exam_kind(document.text, document.file_name) if course else None
    if not course or not kind:
        return None
    parts = [course.title, kind]
    if m := _SET.search("\n".join(document.text[:600].splitlines()[:8])):
        parts.append(f"Set {m.group(1).upper()}")
    date = extract_document_date(document.text)
    if date:
        parts.append(date.month_year())
    elif year := find_year(document.file_name):
        parts.append(str(year))
    return " ".join(parts)


def _spaced(filename: str) -> str:
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", filename)
    return re.sub(r"(?<=[ivx])(?=sem)", " ", re.sub(r"[_\-.()]+", " ", stem), flags=re.I)


def is_study_name(filename: str) -> bool:
    return bool(_STUDY_NAME.search(_spaced(filename)))


def broad_area(text: str) -> tuple[str, str, float, tuple[str, ...]] | None:
    """(category, type, confidence, words) judged by everyday words, for files nothing else explains."""
    words = set(re.findall(r"[a-z]+", text[:20_000].lower()))
    ranked = sorted(((len(words & cues), area) for area, (_, cues) in _CUES.items()), reverse=True)
    (best, area), (second, _) = ranked[0], ranked[1]
    if best < 4 or best - second < 2:
        return None
    found = tuple(sorted(words & _CUES[area][1]))
    return area, _CUES[area][0], round(min(0.60, 0.36 + 0.03 * (best - 3)), 2), found


# A few broad folders, made only when none of the user's own folders fits
_BROAD = {"Research": "Education", "Circulars": "Education", "Utilities": "Finance", "Taxes": "Finance", "Insurance": "Finance",
          "Resumes": "Work", "Employment": "Work", "Meetings": "Work", "Letters": "Personal", "Legal": "Personal"}
_BY_KIND = {".pptx": "Presentations", ".xlsx": "Spreadsheets", ".csv": "Spreadsheets"}


def broad_folder(category: str, study: bool) -> str:
    return "Education" if study else _BROAD.get(category, category)


def folder_for_kind(path: Path) -> str | None:
    return _BY_KIND.get(path.suffix.lower())
