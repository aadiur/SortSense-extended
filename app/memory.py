"""
What the files already filed are about, so that an unclear one can join its own kind.

A deck called LDUR with ten words in it says little by itself. When nearly all of those words also occur in
'ARM architecture part 2', filed in Education a minute ago, it belongs there too. For each file only its most
frequent words are kept, on this computer, and only for as long as the file stays where it was put.
"""
from __future__ import annotations

import logging
import re
import threading
from collections import Counter
from pathlib import Path

from app.storage import read_json_object, write_json

logger = logging.getLogger(__name__)

MAX_FILES, MAX_WORDS = 400, 200
MIN_SHARED, MIN_SHARE = 3, 0.5   # of the words of the unclear file
USUAL_SHARE = 0.6
_WORD = re.compile(r"[^\W\d_]{3,}")
_ORDINARY = frozenset("""the and for are was were with that this from have has had not but you your our his her their they them its will
    can may all any one two who what when where which how why more most other some such than then there these those into out over under
    about after before between only also each been being does did done would could should must just like make made use used using get
    here very first second third last next new old good see show shown let per via etc example examples page slide slides thank thanks
    questions introduction summary overview contents outline conclusion name date time day year part unit chapter title item total number
    value values type types set given find following note notes different same many much long high low big small end start add
    yes please need want take come goes back way work people things""".split())


def key_words(text: str) -> tuple[str, ...]:
    counts = Counter(w for w in _WORD.findall(text[:60_000].lower()) if w not in _ORDINARY)
    return tuple(w for w, _ in counts.most_common(MAX_WORDS))


class FiledMemory:
    def __init__(self, file: Path | None) -> None:
        self._file, self._lock, self._changed = file, threading.Lock(), False
        self.empty = file is None or not file.exists()  # nothing learned yet, e.g. after an update from an older version
        stored = read_json_object(file) if file else {}
        self._files: dict[str, frozenset[str]] = {
            path: frozenset(words.split()) for path, words in stored.items() if isinstance(words, str)}

    def learn(self, path: Path, words: tuple[str, ...]) -> None:
        if len(words) < MIN_SHARED:
            return
        with self._lock:
            self._files.pop(str(path), None)
            self._files[str(path)] = frozenset(words)
            while len(self._files) > MAX_FILES:
                del self._files[next(iter(self._files))]
            self._changed = True

    def closest(self, words: tuple[str, ...]) -> Path | None:
        """The filed document that has most of these words too, if there is one."""
        wanted = frozenset(words)
        with self._lock:
            files = list(self._files.items())
        ranked = []
        for path, known in files:
            shared = len(wanted & known)
            if shared >= MIN_SHARED and shared >= MIN_SHARE * len(wanted):
                ranked.append((shared, -len(known), path))
        for _, _, path in sorted(ranked, reverse=True):
            if Path(path).is_file():  # not moved or deleted by the user since
                return Path(path)
        return None

    def usual_folder(self, extensions: tuple[str, ...]) -> Path | None:
        """Where the clear files of this kind went, when that was nearly always the same folder."""
        with self._lock:
            paths = [Path(p) for p in self._files if p.lower().endswith(extensions)][-60:]
        folders = Counter(p.parent for p in paths if p.is_file())
        if not folders:
            return None
        folder, count = folders.most_common(1)[0]
        return folder if count >= 3 and count >= USUAL_SHARE * folders.total() else None

    def save(self) -> None:
        with self._lock:
            if self._file is None or not self._changed:
                return
            data = {path: " ".join(sorted(words)) for path, words in self._files.items()}
            self._changed = False
        try:
            write_json(self._file, data)
        except OSError as exc:
            logger.warning("Could not save what was learned: %s", exc)
