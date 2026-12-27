"""
SortSense deterministic analyzer: the primary engine. Never uses an LLM or the network.

    NormalizedDocument -> deterministic_analyze_document() -> DocumentAnalysis
"""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from app.analysis_models import DocumentAnalysis
from app.areas import find_area
from app.config import settings
from app.courses import broad_folder, exam_kind, exam_title, find_course, is_study_name
from app.doctypes import BY_SLUG, VAGUE_TYPES, DocType, classify_type, normalize
from app.extraction import (
    DocumentDate,
    extract_document_date,
    extract_organization,
    extract_reference_number,
    find_academic_range,
    find_year,
)
from app.naming import clean_filename, is_generic_filename
from app.topics import classify_topic, clean_title, detect_subject, is_sender_line, suggest_title

if TYPE_CHECKING:
    from app.document import NormalizedDocument

_MAX_CONFIDENCE = 0.92
_AUTO_HINT = 0.70

# Records whose sender helps tell them apart. Utility bills read better without it.
_SENDER_TYPES = {"invoice", "receipt", "bank_statement", "payslip", "insurance", "offer_letter", "loan_document", "internship",
                 "quotation"}
# Records of one person, where the name tells one family member's from another's
_PERSON_TYPES = {"id_document", "admit_card", "marksheet", "student_certificate"}
_PERSON = re.compile(r"(?:^|\s{2,})(?:full |candidate |student )?name(?: of the candidate)?\s*[:\-]?\s+((?:[^\W\d_][\w.']*[ ]?){1,4}?)"
                     r"(?=\s{2,}|\s*$|\s+(?:dob|sex|age|reg)\b)", re.I | re.M)
_CELLS = re.compile(r"[|\t;,]| {2,}")
_PART = re.compile(r"(?:chapter|unit|module|lecture|lesson|tutorial|week|part|experiment|topic|session)_", re.I)
# Titles that say what a document is about but not what it is
_TITLE_AND_LABEL = {"manual", "timetable", "syllabus", "lab_record", "proposal", "invitation"}
_SEMESTER = re.compile(r"\b(semester\s*[-:]?\s*(?:\d+|[ivx]+)|sem\s*[-:]?\s*\d+|spring|fall)\b", re.I)


def _person_name(text: str) -> str | None:
    """Candidate name at the top of a resume."""
    for line in [ln.strip() for ln in text.splitlines() if ln.strip()][:4]:
        words = line.split()
        if 2 <= len(words) <= 4 and all(re.fullmatch(r"[^\W\d_][^\W\d_.'\-]*\.?", w) for w in words) \
                and normalize(line) not in {"curriculum vitae"} and "resume" not in line.lower():
            return line.title() if line.isupper() else line
    return None


def _academic_year(d: DocumentDate | None, text: str) -> str | None:
    explicit = find_academic_range(text)
    if explicit:
        return explicit
    if d is None:
        return None
    if d.month is None:
        # "Fall 2026" starts 2026-2027, "Spring 2026" ends 2025-2026; a bare year is left as a year.
        if re.search(rf"\bspring\s+{d.year}\b", text, re.I):
            return f"{d.year - 1}-{d.year}"
        if re.search(rf"\b(?:fall|autumn)\s+{d.year}\b", text, re.I):
            return f"{d.year}-{d.year + 1}"
        return str(d.year)
    start = d.year if d.month >= settings.academic_year_start_month else d.year - 1
    return f"{start}-{start + 1}"


# Broad types where the document's own words are a better label ("Income Tax Return", "Prescription").
_SPECIFIC_LABEL_TYPES = {"tax_document", "medical_report", "offer_letter", "letter"}


def _label(t: DocType, matched: tuple[str, ...]) -> str:
    if precise := next((name for phrase, name in t.names if phrase in matched), None):
        return precise
    if t.slug in _SPECIFIC_LABEL_TYPES:
        return next((p.title() for p in matched if p in t.strong), t.label)
    return t.label


_TICKET_KINDS = (("Hotel Booking", {"hotel", "nights", "guests", "airbnb", "homestay", "resort", "hosted"}),
                 ("Flight Ticket", {"flight", "airline", "airlines", "airport"}), ("Train Ticket", {"train", "pnr", "coach", "railway"}),
                 ("Bus Ticket", {"bus", "ksrtc", "tnstc", "msrtc", "setc", "volvo", "sleeper", "airavat"}))


def _record_name(t: DocType, text: str, org: str | None, d: DocumentDate | None, matched: tuple[str, ...]) -> str:
    """'<sender> <label> <number> <month year>' using only facts found in the document."""
    parts: list[str] = []
    label = _label(t, matched)
    if t.slug == "resume":
        person = _person_name(text)
        return f"{person} Resume" if person else "Resume"
    if t.slug == "invoice" and "tax invoice" in normalize(text[:3000]):
        label = "Tax Invoice"
    elif t.slug == "travel_ticket" and "boarding pass" in normalize(text[:3000]):
        label = "Boarding Pass"
    elif t.slug == "travel_ticket" and label == t.label:
        words = set(normalize(text[:3000]).split())
        label = next((name for name, clues in _TICKET_KINDS if words & clues), label)
    if org:
        org = re.sub(rf"\s*{re.escape(label)}\s*$", "", org, flags=re.I)  # 'ICICI Bank Credit Card Statement'
        org = org.title().replace(" Of ", " of ") if org.isupper() and len(org.split()) > 2 else org
    if t.slug in _SENDER_TYPES and org and normalize(org) not in normalize(label):
        # "HDFC Bank" + "Bank Statement" -> "HDFC Bank Statement"
        if org.split()[-1].lower() == label.split()[0].lower() and len(org.split()) > 1:
            org = " ".join(org.split()[:-1])
        parts.append(org)
    parts.append(label)
    if t.slug in _PERSON_TYPES:
        if person := _PERSON.search(text[:3000]):
            parts.append(person.group(1).strip().title())
        if t.slug == "id_document":
            return " ".join(parts)  # the only dates on it are of birth and expiry
    if t.slug == "invoice" and (number := extract_reference_number(text)):
        parts.append(number)
    if d and label not in ("Experience Letter", "Relieving Letter"):  # its first date is the day the job began
        parts.append(d.iso() if t.slug == "travel_ticket" else d.month_year())
    return " ".join(parts)


def _suggest_filename(document: "NormalizedDocument", t: DocType | None, subject: str | None,
                      org: str | None, d: DocumentDate | None, matched: tuple[str, ...] = (), area: str = "") -> str:
    """Content-based filename; falls back to the original when the content offers nothing."""
    text = document.text
    slides = document.extension in ("pptx", "ppt")
    if t and t.record and not slides:  # a deck that mentions a vendor is no invoice
        return clean_filename(_record_name(t, text, org, d, matched), document.file_name)
    if document.extension in ("xlsx", "xls", "csv", "ods"):
        rows = [ln.strip() for ln in text[:600].splitlines() if ln.strip()][:2]
        if len(rows) == 2 and not _CELLS.search(rows[0]) and _CELLS.search(rows[1]) and is_generic_filename(document.file_name) \
                and not is_generic_filename(rows[0]) and (heading := clean_title(rows[0])):
            return clean_filename(heading, document.file_name)  # one cell above the table is its title
        return document.file_name  # a row of column names is no title
    opening = next((ln.strip() for ln in text[:600].splitlines() if ln.strip()), "")
    if (not t or t.slug == "letter") and re.match(r"(?:dear|respected)\b", opening, re.I) and is_generic_filename(document.file_name) \
            and not re.search(r"^\s*(?:sub|subject|re)\s*[:\-]", text[:800], re.I | re.M) and (letter := _first_words(text)):
        return clean_filename(letter, document.file_name)
    title = suggest_title(text, subject, org, slides)
    if not title and document.title and not is_generic_filename(document.title):
        title = clean_title(document.title)
    if title:
        name = title
        if area and not subject and is_sender_line(title):
            name = " ".join(p for p in (org or title.replace("_", " "), area, d.month_year() if d else "") if p)
        if subject and normalize(subject) not in normalize(title) and not (t and t.slug in ("timetable", "syllabus")) and (
                len(title.split("_")) <= 4 or _PART.match(title)):
            name = f"{subject}_{title}"
        if t and t.slug in _TITLE_AND_LABEL and not (
                set(normalize(label := _label(t, matched)).split()) & set(normalize(name).split())):
            name = f"{name}_{label}"
        if t and t.slug in ("circular", "meeting_minutes") and d and str(d.year) not in name:
            name = f"{name}_{d.month_year()}"
    elif t:
        name = " ".join(p for p in (subject, _label(t, matched), d.month_year() if d else None) if p)
    else:
        name = _first_words(text) if is_generic_filename(document.file_name) else ""
        if not name:
            return document.file_name
    return clean_filename(name, document.file_name)


def _first_words(text: str) -> str:
    """A letter or a few written lines have no title: 'Letter to Anu', 'Today was slow'."""
    start = next((ln.strip() for ln in text[:600].splitlines() if ln.strip()), "")
    if m := re.match(r"(?:dear|respected|to)\s+(?:the\s+|my\s+)?([^\W\d_]+(?: [A-Z][^\W\d_]+)?)\s*[,:]?$", start, re.I):
        kind = "Leave Request" if re.search(r"\b(?:request|apply for|grant)\b.{0,40}\bleave\b", text[:800], re.I | re.S) else "Letter"
        return f"{kind} to {m.group(1)}"
    words = re.split(r"[.!?;:,]\s|[.!?;:,]$", start)[0].split()[:7]
    return " ".join(words) if len(words) >= 2 and all(re.search(r"[^\W\d_]", w) for w in words) else ""


def _with_names(document: "NormalizedDocument", text: str) -> str:
    """The text, and what its title and file name add to it when they are more than 'scan2'."""
    title = (clean_title(document.title) or "").replace("_", " ") if document.title and not is_generic_filename(document.title) else ""
    stem = Path(document.file_name).stem
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|[\W_\d]+", " ", stem) if not is_generic_filename(document.file_name) else ""
    return "\n".join(p for p in (title, text, name) if p.strip())


def _area(document: "NormalizedDocument", text: str):
    """Slides without a clue are not a personal letter, whatever ordinary words they contain."""
    area = find_area(_with_names(document, text))
    lecture = area and (area.category in ("Medical", "Books") or area.category == "Finance" and area.confidence < 0.64)
    if lecture and document.extension in ("pptx", "ppt"):
        return replace(area, category="Education", label="Study Material")  # slides on a disease are a lecture, not a record
    return None if area and not area.words and document.extension in ("pptx", "ppt") and area.category == "Personal" else area


def deterministic_analyze_document(document: "NormalizedDocument") -> DocumentAnalysis:
    """
    Classify, date, attribute and name a document from evidence in its text and filename.

    Confidence is earned from evidence (see ``app/doctypes.py`` and ``app/topics.py``):
    a phrase mentioned in passing stays well under the auto-move threshold, while a
    heading corroborated by typical fields goes above it. Without readable text only the
    filename is left to go by, and the score is capped at 0.55.
    """
    text = document.text or ""
    has_text = document.extraction_status == "ok" and len(text.strip()) >= 20
    result = classify_type(text if has_text else "", document.file_name)
    doc_type, score = result.doc_type, result.score
    evidence: list[str] = []
    matched = result.matched

    if doc_type and document.extension in ("pptx", "ppt") and doc_type.slug != "resume" and (doc_type.record or not doc_type.study and not set(matched) & set(doc_type.strong)):
        doc_type, score, matched = None, 0.0, ()  # slides on logic gates are no boarding pass

    course = find_course(text) if has_text else None
    if kind := exam_kind(text if has_text else "", document.file_name):
        doc_type, score, matched = BY_SLUG["question_paper"], max(score if doc_type and doc_type.slug == "question_paper" else 0.0,
                                                                  0.80 if course else 0.65), (kind.lower(),)
    elif doc_type and doc_type.slug == "research_paper" and score < 0.50:
        doc_type, score = None, 0.0  # 'introduction' and 'conclusion' are in half of all slides

    topic = classify_topic(text, document.file_name) if has_text else None
    has_topic = bool(topic and topic.subject)
    if doc_type and not doc_type.study and has_topic and score < _AUTO_HINT and topic.confidence > score:
        # e.g. DBMS notes that mention an "invoice" table: the subject is the better explanation
        doc_type, score = None, 0.0

    subject: str | None = None
    if doc_type is None or doc_type.study:
        if course:
            subject = detect_subject(course.title) or course.title
        elif has_topic:
            subject = topic.subject
        elif doc_type:
            subject = detect_subject(f"{document.file_name} {text[:4000]}")
        else:
            subject = detect_subject(Path(document.file_name).stem)  # 'Computer Networks unit 2'

    corpus = f"{normalize(Path(document.file_name).stem)} \n{text[:4000]}"
    found = extract_document_date(text) if has_text else None
    if found is None and (year := find_year(corpus)):
        found = DocumentDate(year)

    if score:
        score += (0.05 if subject else 0.0) + (0.05 if found else 0.0)

    if not has_text:
        confidence = min(0.55, max(0.45, score)) if doc_type else 0.10
    elif doc_type is None:
        confidence = 0.15
    else:
        confidence = max(0.20, score)
        if result.rival and not kind:
            confidence = min(confidence, 0.80)
            evidence.append(f"Also resembles: {result.rival.label}")

    area_label = ""
    category = doc_type.category if doc_type else "General"
    type_slug = doc_type.slug if doc_type else "Unclassified"
    if subject and has_topic and topic.subject == subject:
        evidence.extend(topic.reasons)
        # A clearly established type (question paper...) keeps its category; otherwise the subject decides.
        if score < _AUTO_HINT:
            category = topic.subject
            type_slug = doc_type.slug if doc_type else "Study Material"
            confidence = topic.confidence
    if not doc_type and confidence < 0.35 and (subject or course or is_study_name(document.file_name)):
        category, type_slug, confidence = subject or "Education", "Study Material", 0.50
        evidence.append(f"The {'text' if course else 'name'} points to {subject or 'study material'}")
    elif confidence < 0.45 and (area := _area(document, text if has_text else "")) and (has_text or area.words):  # a vague type is worth less than all the words
        if doc_type and doc_type.study and (area.category == "Education" or not area.words):
            confidence = max(confidence, area.confidence)  # still lecture notes, for a rule about those
        else:
            category, type_slug, confidence = area.category, area.label, area.confidence
            doc_type, area_label = None, area.label
        evidence.append(("Uses" if has_text else "The name has") + " words such as " + ", ".join(area.words[:6]) if area.words else "An ordinary text")
    if doc_type and has_text and not kind and not course and confidence < 0.60 and doc_type.slug not in VAGUE_TYPES \
            and (area := find_area(text)) and area.confidence >= 0.64 and area.category not in (doc_type.category, broad_folder(doc_type.category, doc_type.study)) \
            and broad_folder(area.category, False) != broad_folder(doc_type.category, doc_type.study):
        # 'Receipt' was a guess; all the words together say passport office
        category, type_slug, confidence, doc_type, area_label = area.category, area.label, area.confidence, None, area.label
        evidence.append("Uses words such as " + ", ".join(area.words[:6]))
    if doc_type and doc_type.slug == "lecture_notes" and not (course or has_topic) and set(matched) <= {"notes", "note"}\
            and (area := find_area(text)) and area.words and area.category != "Education":
        category, type_slug, confidence, doc_type, area_label = area.category, area.label, area.confidence, None, area.label  # notes on a garden
    if doc_type and doc_type.slug in VAGUE_TYPES and (area := find_area(text)) and area.words \
            and not (doc_type.slug == "circular" and area.category == "Education"):
        category = area.category  # a certificate of interest is about money, one of fitness about health
    if doc_type:
        evidence.append(f"Looks like {doc_type.label}: " + (", ".join(matched[:5]) or "heading"))
    elif type_slug == "Unclassified" and has_text:
        evidence.append("No subject or document-type evidence found in the extracted text")
    if not has_text:
        evidence.append(f"No usable text extracted (status: {document.extraction_status})")

    confidence = round(min(_MAX_CONFIDENCE, confidence), 2)
    organization = extract_organization(text) if has_text else None
    studyish = doc_type.study if doc_type else bool(subject) or type_slug == "Study Material"
    title = exam_title(document) if has_text else None
    semester = _SEMESTER.search(corpus)

    return DocumentAnalysis(
        document_type=type_slug,
        category=category,
        new_filename=clean_filename(title, document.file_name) if title else (_suggest_filename(document, doc_type, subject, organization, found, result.matched, area_label)
                      if has_text else document.file_name),
        summary=f"[Deterministic Engine] Identified as {type_slug} ({category}) with evidence confidence {confidence:.2f}.",
        confidence=confidence,
        suggested_action="Organize (Deterministic)" if confidence >= _AUTO_HINT else "Review",
        subject=subject,
        organization=organization,
        academic_year=_academic_year(found, corpus) if studyish else None,
        semester=semester.group(1).title() if semester and studyish else None,
        document_date=found.iso() if found else None,
        evidence=evidence,
        source="deterministic",
    )
