"""
Builds assets/words.bin: how much each of some 240,000 English words speaks for each area of life.

    pip install numpy scikit-learn spacy
    python tools/build_words.py <unpacked en_core_web_lg wheel> [--without N,N]

It starts from word vectors (Explosion Vectors, CC0, inside spaCy's en_core_web_lg), in which words of
similar meaning lie close together, and fits a plain linear classifier to tools/samples.txt. Because the
classifier is linear, one number per word and area is all that has to be shipped. ``--without`` leaves
out groups of samples, to measure how it does on documents it has not seen.
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from spacy.strings import hash_string
import msgpack

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app.words import AREAS, HEAD, SMALL, SMALL_WORDS, count_words  # noqa: E402


def read_vectors(root: Path) -> tuple[list[str], np.ndarray]:
    vocab = next(root.rglob("vocab/vectors")).parent
    rows = msgpack.unpackb((vocab / "key2row").read_bytes(), strict_map_key=False)
    chosen: dict[str, int] = {}
    for word in json.loads((vocab / "strings.json").read_text(encoding="utf-8")):
        low = word.lower()
        if re.fullmatch(r"[a-z]{2,20}", low) and (row := rows.get(hash_string(word), -1)) >= 0 and (low not in chosen or word == low):
            chosen[low] = row
    words = sorted(chosen)
    matrix = np.load(vocab / "vectors")[[chosen[w] for w in words]].astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-9
    matrix -= matrix.mean(0)
    return words, matrix / (np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-9)


def main() -> None:
    skip = set(sys.argv[sys.argv.index("--without") + 1].split(",")) if "--without" in sys.argv else set()
    words, vectors = read_vectors(Path(sys.argv[1]))
    index = {w: i for i, w in enumerate(words)}
    x, y = [], []
    for line in (HERE / "samples.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        group, area, text = line.split("|", 2)
        counted = {w: k for w, k in count_words(text.replace("~", "\n")).items() if w in index}
        if group in skip or not counted:
            continue
        weights = np.array(list(counted.values()))
        x.append((weights[:, None] * vectors[[index[w] for w in counted]]).sum(0) / (weights.sum() + 2) * 2.5)
        y.append(AREAS.index(area))
    model = LogisticRegression(C=10, max_iter=4000, class_weight="balanced").fit(np.array(x), y)
    table = vectors @ model.coef_.T * 2.5
    scale = float(np.abs(table).max()) / 127
    blob = "\n".join(words).encode()
    out = HERE.parent / "assets" / "words.bin"
    out.write_bytes(struct.pack("<4sII", b"SSW1", len(words), len(blob)) + struct.pack(f"<{len(AREAS) + 1}f", scale, *model.intercept_)
                    + blob + np.array([m.start() for m in re.finditer(rb"[^\n]+", blob)], dtype="<u4").tobytes()
                    + np.round(table / scale).astype(np.int8).tobytes())
    print(f"{len(y)} samples, {len(words)} words, {out.stat().st_size} bytes; {HEAD=} {SMALL=} {len(SMALL_WORDS)=}")


if __name__ == "__main__":
    main()
