"""
SortSense proposals: the layer between analysis and file moves.

A Proposal is *only a suggestion*. Nothing touches the filesystem until it is approved
(by the user, or by the engine when it does not need review) and
``ProposalManager.execute_approved`` is called. Execution goes
through SafeFileExecutor, so path validation, collision safety, history and Undo
all apply. Pure Python: no Tk, no Ollama.
"""
from __future__ import annotations

import itertools
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from app.areas import AREA_LABELS
from app.config import settings
from app.courses import SLIDES, broad_folder, exam_title, folder_for_kind
from app.doctypes import BY_SLUG, CATEGORY_ALIASES
from app.intent.path_validator import PathValidator
from app.memory import FiledMemory, key_words
from app.naming import _GENERIC_WORDS, choose_filename, clean_filename, clean_folder_name, tidy_filename

if TYPE_CHECKING:
    from app.analysis_models import DocumentAnalysis
    from app.document import NormalizedDocument
    from app.folder_index import FolderIndex
    from app.intent.executor import SafeFileExecutor
    from app.intent.models import OrganizationRule

logger = logging.getLogger(__name__)

WEAK = 0.50  # below this, files filed earlier are a better guide than the words in this one
PENDING, APPROVED, REJECTED, EXECUTED, FAILED = "pending", "approved", "rejected", "executed", "failed"
EXECUTING = "executing"

_ids = itertools.count(1)


@dataclass(frozen=True)
class RuleOutcome:
    """What the user's saved rules decided for one document."""
    rule: "OrganizationRule | None" = None
    destination: Path | None = None        # None => the rule only affects naming
    filename: str | None = None
    certain: bool = True                   # matched on facts, not on a weak classification
    warnings: tuple[str, ...] = ()
    needs_review: bool = False


@dataclass
class Proposal:
    source_path: Path
    original_name: str
    proposed_name: str
    category: str
    destination_dir: Path | None          # None => user must choose a destination
    confidence: float
    evidence: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    engine: str = "deterministic"
    needs_review: bool = True
    status: str = PENDING
    error: str | None = None
    operation_id: str | None = None
    executed_path: Path | None = None
    by_user: bool = True                  # False when the engine approved it by itself
    rule: "OrganizationRule | None" = None
    words: tuple[str, ...] = ()           # what its text is about, for FiledMemory
    id: int = field(default_factory=lambda: next(_ids))

    @property
    def weak(self) -> bool:
        """Read, but with little to go by: better decided after the clearer files."""
        return self.rule is None and bool(self.words) and self.confidence < WEAK

    @property
    def renamed(self) -> bool:
        return self.proposed_name != self.original_name


def _own_title(source: Path, text: str) -> bool:
    stem = re.sub(r"\W|_", "", Path(tidy_filename(source.name)).stem).lower()
    first = [re.sub(r"\W|_", "", ln).lower() for ln in text[:600].splitlines() if ln.strip()][:2]
    return len(stem) >= 3 and re.search(r"[^\W\d]", stem) is not None and stem not in _GENERIC_WORDS and (
        stem in first or stem == re.split(r"[\W_]", text.strip().lower(), maxsplit=1)[0])


def build_proposal(
    document: "NormalizedDocument",
    analysis: "DocumentAnalysis",
    base_dir: Path | None = None,
    threshold: float | None = None,
    outcome: RuleOutcome | None = None,
    folder_index: "FolderIndex | None" = None,
    memory: FiledMemory | None = None,
) -> Proposal:
    """
    Turn an analysis into a Proposal.

    Destination, in order: the user's rule, an existing folder that fits, one of a few broad
    folders, a folder that holds files with such a name, a folder for this kind of file. Only
    when none of those is left does the file wait for the user: every move can be undone, and a
    queue with everything in it helps nobody.
    """
    from app.validation import validate_analysis

    base = Path(base_dir or settings.sorted_base_dir)
    thr = settings.confidence_threshold if threshold is None else threshold
    source = Path(document.file_path)
    warnings: list[str] = []
    evidence = list(analysis.evidence or [])
    confidence = analysis.confidence
    ruled = outcome is not None and outcome.rule is not None
    words = key_words(document.text) if document.extraction_status == "ok" else ()
    near = similar = None

    validation = validate_analysis(document, analysis)
    warnings += [f"Validation: {issue}" for issue in validation.issues]
    # A wrong extension is corrected by the naming policy, so it is not a reason to stop
    critical = [i for i in validation.issues if "does not end with correct extension" not in i]

    unknown = (
        analysis.category.strip().lower() in {"", "general"}
        or analysis.document_type == "Unclassified"
        or analysis.confidence < 0.35
    )
    if document.extraction_status not in ("ok", "unsupported"):
        warnings.append(f"Could not read content ({document.extraction_status}).")

    name = choose_filename(source.name, analysis.new_filename if document.extraction_status == "ok" else "",
                           force=bool(exam_title(document)), sure=not unknown)
    if _own_title(source, document.text):
        name = choose_filename(source.name, "")  # 'JK FF.pptx' starts with 'JK FF': that is its title
    category = "Unclassified" if unknown else clean_folder_name(analysis.category, "Unsorted")
    destination: Path | None = None
    needs_review = False

    if ruled:
        evidence.append(f"Matched saved rule '{outcome.rule.rule_name}'")
        name = outcome.filename or name
    if outcome is not None:
        warnings += outcome.warnings
        needs_review = outcome.needs_review

    if ruled and outcome.destination is not None:
        destination = Path(outcome.destination)
        category = analysis.category if not unknown else outcome.rule.rule_name
        needs_review = needs_review or not (outcome.certain or confidence >= thr)
    else:
        match = folder_index.match(document, analysis) if folder_index else None
        near = memory.closest(words) if memory and (unknown or analysis.confidence < WEAK) else None
        if match and match.ambiguous and not near:
            warnings.append("Several folders fit equally well: "
                            + ", ".join(str(p) for p in (match.path, *match.alternatives)))
        if near:
            destination, confidence = near.parent, max(confidence, WEAK - 0.01)
            category = near.parent.name
            evidence.append(f"Uses the same words as '{near.name}'")
        elif match:
            destination, confidence = match.path, match.confidence
            category = match.path.name if unknown else category
            evidence.append(match.reason)
        elif not unknown and not (similar := folder_index.similar(source.name)
                                  if folder_index and analysis.document_type in AREA_LABELS and not analysis.subject else None):
            known = BY_SLUG.get(analysis.document_type)
            study = known.study if known else bool(analysis.subject) or analysis.document_type == "Study Material"
            destination = _broad_destination(base, broad_folder(analysis.category, study), folder_index)
        elif folder_index and (similar := similar or folder_index.similar(source.name)):
            destination, confidence = similar, max(confidence, 0.50)
            evidence.append(f"Folder '{similar.name}' holds a file with a similar name")
        elif memory and source.suffix.lower() in SLIDES and (usual := memory.usual_folder(SLIDES)):
            destination, confidence = usual, max(confidence, 0.45)
            evidence.append(f"Your other presentations are in '{usual.name}'")
        elif kind := folder_for_kind(source):
            destination, confidence = _broad_destination(base, kind, folder_index), max(confidence, 0.40)
            evidence.append(f"Goes with your {kind.lower()}")
        else:
            warnings.append("Nothing in this file says where it belongs - choose a destination yourself.")
        if destination is not None and unknown:
            category = destination.name
        needs_review = needs_review or destination is None or confidence < thr
        if confidence < thr:
            warnings.append(f"Confidence {confidence:.2f} is below the review threshold {thr:.2f}.")

    proposal = Proposal(source, source.name, name, category, destination, confidence, evidence, warnings,
                        analysis.source or "deterministic", needs_review=needs_review or bool(critical),
                        rule=outcome.rule if ruled else None, words=words)
    if destination is not None and (destination / name).exists():
        proposal.warnings.append("A file with this name already exists there; a numbered copy will be created.")
    return proposal


def propose_by_kind(path: Path, base_dir: Path | None = None, folder_index: "FolderIndex | None" = None) -> Proposal | None:
    """Photos, videos, archives, programs...: nothing to read, so the kind of file decides. The name stays."""
    kind = folder_for_kind(path)
    if kind is None or path.with_name(f"{path.stem}_files").is_dir():  # a saved web page needs its folder beside it
        return None
    destination, confidence = _broad_destination(Path(base_dir or settings.sorted_base_dir), kind, folder_index), 0.95
    return Proposal(path, path.name, tidy_filename(path.name), destination.name, destination, confidence,
                    [f"Goes with your {kind.lower()}"], needs_review=confidence < settings.confidence_threshold)


def _broad_destination(base: Path, name: str, folder_index: "FolderIndex | None") -> Path:
    """A folder the user already has for this, by any of its usual names, or a new one."""
    folder = clean_folder_name(name, "Unsorted")
    for alias in (folder, *CATEGORY_ALIASES.get(folder, ())) if folder_index else ():
        if existing := folder_index.find_by_name(alias):
            return existing
    return base / folder


class ProposalManager:
    """Holds proposals, applies user edits, executes only approved ones."""

    def __init__(self, executor: "SafeFileExecutor | None" = None, base_dir: Path | None = None,
                 memory: FiledMemory | None = None) -> None:
        self.memory = memory
        self._lock = threading.RLock()
        self._items: dict[int, Proposal] = {}
        self._executor = executor
        self.base_dir = Path(base_dir or settings.sorted_base_dir)

    # -- queue ---------------------------------------------------------------
    def add(self, proposal: Proposal) -> Proposal:
        with self._lock:
            for old in list(self._items.values()):
                if old.source_path == proposal.source_path and old.status in (PENDING, APPROVED, FAILED):
                    del self._items[old.id]
            self._items[proposal.id] = proposal
            return proposal

    def get(self, pid: int) -> Proposal | None:
        with self._lock:
            return self._items.get(pid)

    def items(self, status: str | None = None) -> list[Proposal]:
        with self._lock:
            return [p for p in self._items.values() if status is None or p.status == status]

    def counts(self) -> dict[str, int]:
        with self._lock:
            out = {s: 0 for s in (PENDING, APPROVED, REJECTED, EXECUTING, EXECUTED, FAILED)}
            for p in self._items.values():
                out[p.status] += 1
            return out

    def remove(self, pid: int) -> None:
        with self._lock:
            self._items.pop(pid, None)

    # -- user edits ----------------------------------------------------------
    def set_name(self, pid: int, name: str) -> Proposal:
        with self._lock:
            p = self._require_open(pid)
            p.proposed_name = clean_filename(name, p.original_name)
            return p

    def set_destination(self, pid: int, directory: str | Path) -> Proposal:
        with self._lock:
            p = self._require_open(pid)
            res = PathValidator.validate_destination_path(directory)
            if not res.valid:
                raise ValueError("; ".join(res.issues))
            p.destination_dir = res.resolved_path
            p.category = res.resolved_path.name or p.category
            p.needs_review = False if p.confidence >= settings.confidence_threshold else p.needs_review
            return p

    def set_category(self, pid: int, category: str) -> Proposal:
        """Change the category; destination becomes <base>/<category>."""
        folder = clean_folder_name(category)
        if not folder:
            raise ValueError("Category cannot be empty.")
        with self._lock:
            p = self._require_open(pid)
            p.category = folder
            p.destination_dir = self.base_dir / folder
            return p

    def approve(self, pid: int, by_user: bool = True) -> Proposal:
        with self._lock:
            p = self._require_open(pid)
            if p.destination_dir is None:
                raise ValueError("Choose a destination folder before approving.")
            p.status, p.by_user = APPROVED, by_user
            return p

    def reject(self, pid: int) -> Proposal:
        """Rejected files are never touched."""
        with self._lock:
            p = self._require_open(pid)
            p.status = REJECTED
            return p

    def reopen(self, pid: int) -> Proposal:
        """Take a rejection back."""
        with self._lock:
            p = self._require_open(pid)
            if p.status == REJECTED:
                p.status = PENDING
            return p

    def approve_many(self, pids: list[int]) -> tuple[list[int], dict[int, str]]:
        done: list[int] = []
        errors: dict[int, str] = {}
        for pid in pids:
            try:
                self.approve(pid)
                done.append(pid)
            except ValueError as exc:
                errors[pid] = str(exc)
        return done, errors

    def _require_open(self, pid: int) -> Proposal:
        p = self._items.get(pid)
        if p is None:
            raise KeyError(f"Unknown proposal {pid}")
        if p.status in (EXECUTING, EXECUTED):
            raise ValueError("Proposal already executed.")
        return p

    # -- execution -----------------------------------------------------------
    def execute_approved(self, ids: list[int] | None = None) -> tuple[int, int, list[str]]:
        """Move ONLY approved proposals. Returns (succeeded, failed, errors)."""
        if self._executor is None:
            from app.intent.executor import SafeFileExecutor
            self._executor = SafeFileExecutor()
        ok = bad = 0
        errors: list[str] = []
        with self._lock:
            targets = [p for p in self._items.values()
                       if p.status == APPROVED and (ids is None or p.id in ids)]
            for p in targets:  # claimed: a second concurrent call must not run them again
                p.status = EXECUTING
        for p in targets:
            try:
                if p.destination_dir is None:
                    raise ValueError("No destination chosen.")
                record = self._executor.execute_move(
                    p.source_path, Path(p.destination_dir), p.proposed_name, rule=p.rule,
                    mode_name="rule" if p.rule else p.engine, confidence=p.confidence,
                    reason="; ".join(p.evidence[:3]) or None, by_user=p.by_user)
                p.status, p.operation_id, p.error = EXECUTED, record.operation_id, None
                p.executed_path = Path(record.destination_path)
                if self.memory and (p.by_user or p.rule or p.confidence >= WEAK):  # guesses teach nothing
                    self.memory.learn(p.executed_path, p.words)
                ok += 1
            except Exception as exc:  # partial failure: keep going, report it
                p.status, p.error = FAILED, str(exc)
                errors.append(f"{p.original_name}: {exc}")
                bad += 1
        return ok, bad, errors
