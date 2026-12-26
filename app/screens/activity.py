"""Activity log: what SortSense notices and does, as it happens."""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app import ui_kit as ui
from app.screens.common import crumbs
from app.ui_table import Cell, Column, ListPanel, Row

_MAX_EVENTS = 500
_FILTERS = {
    "All events": None,
    "Detected": {"Detected"},
    "Moved": {"Moved"},
    "Renamed": {"Renamed"},
    "Needs review": {"Needs review"},
    "Undone": {"Undone"},
    "Errors": {"Error", "Failed"},
    "Other": {"Skipped", "Review", "Settings", "Info"},
}


@dataclass(frozen=True)
class Event:
    number: int
    time: datetime
    label: str
    tone: str
    file: str
    detail: str


class ActivityScreen:
    def _create_activity_frame(self):
        frame, actions = self._page("Activity log", "A live record of detected changes and file organization activity.")
        self._live_button = ui.Button(actions, "Live", self._resume_live, tip="New events appear by themselves. "
                                      "The list stays still while you read older ones")
        self._live_button.pack(side="left", padx=(0, 12))
        self._event_filter = ui.Dropdown(actions, list(_FILTERS), lambda _v: self._refresh_event_log(to_top=True), width=130)
        self._event_filter.pack(side="left", padx=(0, 12))
        ui.Button(actions, "Edit rules", self.show_rules, icon="sliders-horizontal").pack(side="left", padx=(0, 12))
        self._review_button(actions).pack(side="left")

        self._events_list = ListPanel(
            frame, [Column("Time", 98), Column("Event", 148), Column("File", 170, 1), Column("Details", 170, 1)],
            empty=("No activity yet", ""), row_height=36, header=36, margin=2)
        self._events_list.table.on_scroll = lambda _top: self._show_live()
        self._events_list.grid(row=2, column=0, sticky="new", pady=(0, 24))
        frame.grid_rowconfigure(2, weight=1)
        return frame

    def _show_live(self):
        running = self.engine.running
        paused = self._events_list.table.scrolled
        self._live_button.set(text="Not watching" if not running else "Paused" if paused else "Live",
                              dot=ui.COLOR_DISABLED if not running else ui.COLOR_REVIEW_DOT if paused else ui.COLOR_SUCCESS_DOT)

    def _resume_live(self):
        self._events_list.table.to_top()
        self._show_live()

    def _refresh_event_log(self, to_top: bool = False):
        wanted = _FILTERS[self._event_filter.value]
        shown = [e for e in self._events if (wanted is None or e.label in wanted) and self._matches(e.file, e.detail)]
        self._events_list.set_rows([
            Row(e.number, [Cell(f"{e.time:%H:%M:%S}"), Cell(e.label, dot=ui.DOTS[e.tone]),
                           Cell(e.file, icon=ui.file_icon(e.file)) if e.file else Cell(""), Cell(e.detail)])
            for e in shown], empty=(
            ("No matching events", "Try another filter or name.") if self._events else
            ("No activity yet", f"New files in {self._watched_name()} are listed here as they arrive.")))
        if to_top:
            self._events_list.table.to_top()
        self._show_live()

    # -- recording ---------------------------------------------------------------
    def _add_event(self, label: str, tone: str, file: str, detail: str, time: datetime | None = None):
        """Record something that happened. Tk thread only."""
        time = time or datetime.now()
        print(f"[{time:%H:%M:%S}] {label}: {' - '.join(t for t in (file, detail) if t)}")
        self._event_number += 1
        self._events.insert(0, Event(self._event_number, time, label, tone, file, detail))
        del self._events[_MAX_EVENTS:]
        self._touch("Activity log")

    def _log_move(self, original: str, target: Path):
        """A finished move, and the new name when it got one."""
        target = Path(target)
        if target.name != original:
            self._add_event("Renamed", "info", original, f"Renamed to {target.name}")
        self._add_event("Moved", "success", target.name, f"Moved to {crumbs(target.parent)}")

    def _log_raw(self, msg: str):
        """Add a message to the Activity log. '[Review] text' is shown as the event 'Review'."""
        text = msg.strip()
        match = re.match(r"\[(\w+)\]\s*(.*)", text, re.S)
        if match:
            self._add_event(match[1], "neutral", "", match[2])
        elif text.startswith("ERROR"):
            self._add_event("Error", "error", "", text.removeprefix("ERROR").lstrip(": "))
        else:
            self._add_event("Info", "neutral", "", text)

    def log_error(self, msg: str):
        """Alias preserved for backward compatibility."""
        self._log_raw(f"ERROR: {msg}\n")
