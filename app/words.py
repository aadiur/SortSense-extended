"""
What a text is about, judged by the meaning of its words: 'monolith' speaks for work, 'coracle' for travel.

assets/words.bin holds seven small numbers for each of 240,000 English words (see tools/build_words.py).
Adding them up takes a millisecond; there is no model to run and nothing leaves the computer.
"""
from __future__ import annotations

import logging
import math
import re
import struct
from functools import lru_cache

from app.resources import get_resource_path

logger = logging.getLogger(__name__)

AREAS = ("Books", "Education", "Employment", "Finance", "Medical", "Personal", "Travel")
HEAD, SMALL = 1.5, 0.4  # a word in the first line counts more, a small word such as 'the' less
SMALL_WORDS = frozenset("""a about above after again all also am among an and any are as at back be because been before being below between both but by
    can could did do does done down during each else etc even every few first for from full further get give go had has have he her here hers him his
    how however i if in into is it its keep last least less made many may me might mine more most much must my name never next no nor not nothing now
    of off often on once one only or other others our out over own part per please put quite rather re really same say see seem she should show side
    since so some still such take ten than that the their them then there these they this those three through thus to together too top two under until
    up upon us used using various very via was we well were what when where which while who whole whom whose why will with within without would yet you
    your""".split())


def count_words(text: str) -> dict[str, float]:
    """The different English words of *text* and what each counts."""
    found: dict[str, float] = {}
    for i, line in enumerate(ln for ln in text[:20_000].splitlines() if ln.strip()):
        for word in re.findall(r"[a-z]+", line.lower()):
            if len(word) > 1:
                found[word] = max(found.get(word, 0.0), (HEAD if i == 0 else 1.0) * (SMALL if word in SMALL_WORDS else 1.0))
    return found


class _Table:
    """Looked up in place by bisection, so 4 MB stay 4 MB instead of a dictionary of 30."""

    def __init__(self, data: bytes) -> None:
        magic, self.count, size = struct.unpack_from("<4sII", data)
        if magic != b"SSW1":
            raise ValueError("not a word table")
        at = struct.calcsize("<4sII")
        self.scale, *self.base = struct.unpack_from(f"<{len(AREAS) + 1}f", data, at)
        at += 4 * (len(AREAS) + 1)
        self.words = data[at:at + size]
        self.starts = memoryview(data)[at + size:at + size + 4 * self.count]
        self.values = memoryview(data)[at + size + 4 * self.count:].cast("b")

    def _start(self, i: int) -> int:
        return int.from_bytes(self.starts[4 * i:4 * i + 4], "little") if i < self.count else len(self.words) + 1

    def row(self, word: str) -> memoryview | None:
        key, low, high = word.encode(), 0, self.count
        while low < high:
            mid = (low + high) // 2
            here = self.words[self._start(mid):self._start(mid + 1) - 1]
            if here == key:
                return self.values[mid * len(AREAS):(mid + 1) * len(AREAS)]
            low, high = (mid + 1, high) if here < key else (low, mid)
        return None


@lru_cache(maxsize=1)
def _table() -> _Table | None:
    try:
        return _Table(get_resource_path("assets/words.bin").read_bytes())
    except (OSError, ValueError, struct.error) as exc:
        logger.warning("The word table cannot be used: %s", exc)
        return None


def weigh(text: str) -> tuple[dict[str, float], dict[str, list[str]]] | None:
    """Log-probability of each area and the words that speak loudest for it. None with too little to go by."""
    table = _table()
    if table is None:
        return None
    totals, sum_of_weights, speaks = [0.0] * len(AREAS), 0.0, []
    telling = strange = 0
    for word, weight in count_words(text).items():
        row = table.row(word)
        if row is None:
            strange += len(word) > 3
            continue
        telling += word not in SMALL_WORDS
        sum_of_weights += weight
        for i, value in enumerate(row):
            totals[i] += weight * value
        if word not in SMALL_WORDS:
            speaks.append((word, list(row)))
    if telling < 2 or telling < 6 and strange > telling:
        return None
    scores = [b + t * table.scale / (sum_of_weights + 2) for b, t in zip(table.base, totals)]
    top = max(scores)
    log_sum = top + math.log(sum(math.exp(s - top) for s in scores))
    loudest = {area: [w for v, w in sorted(((row[i] - sum(row) / len(row), w) for w, row in speaks), reverse=True)[:6] if v > 0]
               for i, area in enumerate(AREAS)}
    return {area: s - log_sum for area, s in zip(AREAS, scores)}, loudest


def known_share(words: set[str]) -> float:
    """How many of the longer words are words at all; 1.0 for other scripts, which the table does not hold."""
    table, long = _table(), [w for w in words if len(w) >= 3 and w.isascii() and w.isalpha()]
    return sum(table.row(w) is not None for w in long) / len(long) if table and long else 1.0
