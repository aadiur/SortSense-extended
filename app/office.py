"""
Text from Word, PowerPoint and Excel files (.docx, .pptx, .xlsx), with the standard library only.

These are ZIP archives of XML. Downloads are untrusted: sizes are capped and documents that
declare a DTD (never written by Office, used for entity-expansion attacks) are refused.
"""
from __future__ import annotations

import re
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree

MAX_PART_BYTES = 30 * 1024 * 1024
MAX_PARTS = 60          # slides or sheets; names and types are settled long before that
MAX_CELLS = 5000


class OfficeError(ValueError):
    pass


class EncryptedOfficeFile(OfficeError):
    pass


def _local(element) -> str:
    return str(element.tag).rpartition("}")[2]


def _xml(archive: zipfile.ZipFile, name: str):
    with archive.open(name) as part:
        data = part.read(MAX_PART_BYTES + 1)
    if len(data) > MAX_PART_BYTES:
        raise OfficeError(f"{name} is too large")
    if b"<!DOCTYPE" in data[:4096] or b"<!ENTITY" in data or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise OfficeError(f"{name} contains unexpected XML")
    return ElementTree.fromstring(data)


def _paragraphs(root) -> list[str]:
    """One line per paragraph. Word and PowerPoint both use <p> paragraphs with <t> text."""
    lines = []
    for paragraph in root.iter():
        if _local(paragraph) != "p":
            continue
        parts = []
        for node in paragraph.iter():
            kind = _local(node)
            if kind == "t":
                parts.append(node.text or "")
            elif kind in ("tab", "br", "cr"):
                parts.append(" ")
        if text := "".join(parts).strip():
            lines.append(text)
    return lines


def _numbered(names: list[str], pattern: str) -> list[str]:
    found = [(int(m.group(1)), n) for n in names if (m := re.fullmatch(pattern, n))]
    return [n for _, n in sorted(found)][:MAX_PARTS]


def _docx(archive: zipfile.ZipFile, names: list[str]) -> tuple[list[str], int | None]:
    # Letterheads often hold the only mention of the organization, so headers come first
    parts = _numbered(names, r"word/header(\d+)\.xml") + ["word/document.xml"]
    lines: list[str] = []
    for part in parts:
        lines += [ln for ln in _paragraphs(_xml(archive, part)) if part == "word/document.xml" or ln not in lines]
    return lines, None


def _pptx(archive: zipfile.ZipFile, names: list[str]) -> tuple[list[str], int | None]:
    slides = _numbered(names, r"ppt/slides/slide(\d+)\.xml")
    if not slides:
        raise OfficeError("no slides")
    lines = [ln for s in slides for ln in _paragraphs(_xml(archive, s))]
    for part in _numbered(names, r"ppt/diagrams/data(\d+)\.xml") + _numbered(names, r"ppt/notesSlides/notesSlide(\d+)\.xml"):
        lines += [ln for ln in _paragraphs(_xml(archive, part)) if not ln.isdigit()]
    return lines, len(slides)


def _xlsx(archive: zipfile.ZipFile, names: list[str]) -> tuple[list[str], int | None]:
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        for item in _xml(archive, "xl/sharedStrings.xml"):
            shared.append("".join(t.text or "" for t in item.iter() if _local(t) == "t"))
    lines, cells = [], 0
    for sheet in _numbered(names, r"xl/worksheets/sheet(\d+)\.xml"):
        for row in _xml(archive, sheet).iter():
            if _local(row) != "row":
                continue
            values = []
            for cell in row:
                raw = "".join(n.text or "" for n in cell.iter() if _local(n) in ("v", "t"))
                if cell.get("t") == "s":
                    raw = shared[int(raw)] if raw.isdigit() and int(raw) < len(shared) else ""
                if raw.strip():
                    values.append(raw.strip())
            cells += len(values)
            if values:
                lines.append("  ".join(values))
            if cells > MAX_CELLS:
                return lines, None
    return lines, None


def pictures_of(path: Path, limit: int = 4) -> list[bytes]:
    """The largest pictures: many decks are screenshots of a book with a title above them."""
    try:
        with zipfile.ZipFile(path) as archive:
            found = [i for i in archive.infolist() if re.search(r"/media/[^/]+\.(?:png|jpe?g|bmp|tiff?)$", i.filename, re.I)
                     and 8_000 < i.file_size <= MAX_PART_BYTES]
            found.sort(key=lambda i: i.file_size, reverse=True)
            return [archive.read(i) for i in found[:limit]]
    except (zipfile.BadZipFile, KeyError, NotImplementedError, RuntimeError, OSError, EOFError, zlib.error):
        return []


_READERS = {"docx": _docx, "pptx": _pptx, "xlsx": _xlsx}
OLD_EXTENSIONS = frozenset({"doc", "ppt"})
OFFICE_EXTENSIONS = frozenset(_READERS) | OLD_EXTENSIONS
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_PLAIN_RUN = re.compile(rb"[\x20-\x7e\x85\x91-\x97\xa0-\xff\r\t\x07\x0b]{12,}")
_WIDE_RUN = re.compile(rb"(?:[\x20-\x7e\xa0-\xff\r\t\x07\x0b]\x00|[\x10-\x3f]\x20){6,}")


def _old_ppt(data: bytes) -> str:
    """Every text of a slide is a record: 0x0FA0 holds UTF-16, 0x0FA8 one byte per letter."""
    parts, at = [], 0
    for m in re.finditer(rb"\x00\x00(\xa0|\xa8)\x0f(.{4})", data, re.S):
        size = int.from_bytes(m.group(2), "little")
        if m.start() >= at and 0 < size < 20_000:
            raw = data[m.end():m.end() + size]
            parts.append(raw.decode("utf-16-le" if m.group(1) == b"\xa0" else "cp1252", "ignore"))
            at = m.end() + size
    return "\n".join(parts)


def _old_doc(data: bytes) -> str:
    """The text lies in one piece near the start, as plain or wide letters; style and font names follow it."""
    plain = [(m.start(), m.group().decode("cp1252", "ignore")) for m in _PLAIN_RUN.finditer(data)]
    wide = [(m.start(), m.group().decode("utf-16-le", "ignore")) for m in _WIDE_RUN.finditer(data)]
    best = max(plain + wide, key=lambda run: len(set(run[1].split())), default=(0, ""))[1]
    return best if sum(c.isalpha() or c.isspace() for c in best) >= 0.6 * len(best) else ""


def _read_old(path: Path) -> str:
    with path.open("rb") as f:
        data = f.read(MAX_PART_BYTES)
    if not data.startswith(_OLE):
        raise OfficeError("not an Office 97-2003 file")
    if "EncryptedPackage".encode("utf-16-le") in data or "EncryptedSummary".encode("utf-16-le") in data:
        raise EncryptedOfficeFile("password-protected")
    text = (_old_ppt if path.suffix.lower() == ".ppt" else _old_doc)(data)
    lines = [re.sub(r"[^\S\n]+", " ", ln).strip() for ln in re.split(r"[\r\n\x07\x0b]+", text)]
    return "\n".join(ln for ln in lines if ln and not re.match(r"(?:Click to (?:edit|add)|(?:Second|Third|Fourth|Fifth) level)", ln))


def read_office(path: Path) -> tuple[str, int | None, str | None]:
    """Return (text, slide_count, title). Raises OfficeError when the file cannot be read."""
    if path.suffix.lower().lstrip(".") in OLD_EXTENSIONS:
        try:
            return _read_old(path), None, None
        except OSError as exc:
            raise OfficeError(str(exc)) from exc
    with path.open("rb") as f:
        if f.read(8) == _OLE:  # Office wraps encrypted files in this format
            raise EncryptedOfficeFile("password-protected, or an old Office format")
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            lines, count = _READERS[path.suffix.lower().lstrip(".")](archive, names)
            title = None
            if "docProps/core.xml" in names:
                try:
                    title = next((n.text for n in _xml(archive, "docProps/core.xml") if _local(n) == "title"), None)
                except (OfficeError, ElementTree.ParseError):
                    pass  # a broken title must not lose the text
    except OfficeError:
        raise
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, NotImplementedError, RuntimeError, OSError, EOFError,
            zlib.error) as exc:
        raise OfficeError(str(exc)) from exc
    return "\n".join(lines), count, title
