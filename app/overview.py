"""Figures for the first screen: what SortSense did in the last seven days, from the history."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    from app.engine import SortSenseEngine
    from app.intent.models import OperationRecord

DAYS = 7


def folder_label(folder: Path) -> str:
    """'Bills', or 'Bills 2026' when the folder's own name says too little."""
    return f"{folder.parent.name} {folder.name}" if folder.name[:1].isdigit() and folder.parent.name else folder.name


def local_day(timestamp: str) -> date | None:
    """History is stored in UTC; people think in their own days."""
    try:
        return datetime.fromisoformat(timestamp).astimezone().date()
    except ValueError:
        return None


def summarize(records: Iterable["OperationRecord"], today: date | None = None) -> dict:
    today = today or datetime.now().date()
    days = [today - timedelta(days=n) for n in range(DAYS - 1, -1, -1)]
    per_day: Counter[date] = Counter()
    folders: Counter[Path] = Counter()
    automatic = by_user = undone = 0
    for record in records:
        day = local_day(record.timestamp)
        if day is None or not days[0] <= day <= today:
            continue
        if record.status == "undone":
            undone += 1
        elif record.status == "success":
            per_day[day] += 1
            folders[Path(record.destination_path).parent] += 1
            automatic += record.by_user is False
            by_user += record.by_user is True
    return {
        "days": [{"date": d.isoformat(), "count": per_day[d]} for d in days],
        "filed": sum(per_day.values()), "undone": undone, "automatic": automatic, "by_user": by_user,
        "folders": [{"name": folder_label(f), "path": str(f), "count": n} for f, n in folders.most_common()],
    }


def folder_choices(engine: "SortSenseEngine", limit: int = 8) -> list[dict]:
    """Folders worth offering for a file: the ones used most, then the user's own top folders."""
    used = Counter(Path(r.destination_path).parent for r in engine.history.get_history() if r.status == "success")
    found = [f for f, _ in used.most_common() if f.is_dir()]
    found += sorted((f.path for f in engine.folders.folders()), key=lambda p: (len(p.parts), p.name.lower()))
    return [{"name": folder_label(p), "path": str(p)} for p in list(dict.fromkeys(found))[:limit]]
