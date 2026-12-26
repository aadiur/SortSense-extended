"""History and undo: every move, grouped by day, with a way back."""

import threading
from pathlib import Path

from app import ui_kit as ui
from app.screens.common import crumbs, day_name, local_time, words
from app.ui_table import Action, Cell, Column, ListPanel, Row

_ENGINE_NAMES = {"deterministic": "offline engine", "gemma": "local AI"}
_STEP = 100  # moves shown at once


def engine_name(source: str) -> str:
    """Plain words for the engine names used internally and in the history file."""
    return _ENGINE_NAMES.get(source, source.replace("_", " "))


class HistoryScreen:
    def _create_history_frame(self):
        frame, actions = self._page("History & undo", "Recent file moves and renames. You can undo a move to restore the "
                                    "file to its previous location and name.", crumb="history")
        ui.Button(actions, "Refresh history", self._refresh_history_list, icon="refresh-cw").pack(side="left")
        self._history_area = ui.ScrollArea(frame)
        self._history_area.grid(row=2, column=0, sticky="nsew")
        frame.grid_rowconfigure(2, weight=1)
        self._history_area.inner.grid_columnconfigure(0, weight=1)
        self._history_limit = _STEP
        self._history_panels: list[ListPanel] = []
        self._more_button = ui.Button(self._history_area.inner, "Show older moves", self._show_older)
        self._history_tables = {}
        return frame

    def _refresh_history_list(self):
        records = [r for r in self.history_manager.get_history()
                   if self._matches(Path(r.original_path).name, Path(r.destination_path).name)]
        days: dict[str, list] = {}
        for r in records[:self._history_limit]:
            days.setdefault(day_name(local_time(r.timestamp)), []).append(r)
        if not days:
            days[""] = []

        # Panels are reused, so the view does not jump
        while len(self._history_panels) > len(days):
            self._history_panels.pop().destroy()
        while len(self._history_panels) < len(days):
            at = len(self._history_panels)
            panel = ListPanel(self._history_area.inner,
                              [Column("Time", 86), Column("Filename (renamed from)", 200, 3), Column("Destination folder", 140, 2),
                               Column("", 122, align="right")],
                              "History", header_fill=False, row_height=51, inset=20, margin=8)
            panel.grid(row=at, column=0, sticky="ew", pady=(0, 24))
            self._history_panels.append(panel)

        searching = bool(self._search_text())
        for panel, (day, group) in zip(self._history_panels, days.items()):
            panel.title.configure(text=day or ("No matching moves" if searching else "No files moved yet"))
            panel.set_rows([self._history_row(r) for r in group], empty=("", "Try another file name." if searching else
                           "Every file SortSense moves is listed here, and can be moved back."))
        if len(records) > self._history_limit:
            self._more_button.grid(row=len(days), column=0, pady=(0, 24))
        else:
            self._more_button.grid_forget()

    def _history_row(self, r) -> Row:
        when, target, original = local_time(r.timestamp), Path(r.destination_path), Path(r.original_path)
        facts = [f"Moved by {engine_name(r.mode)}", f"Rule: {r.rule_name}" if r.rule_name else "",
                 f"{r.confidence:.0%} sure" if r.confidence is not None else ""]
        name = Cell(target.name, f"Renamed from: {original.name}" if original.name != target.name else "",
                    icon=ui.file_icon(target.name), icon_size=20, strong=True, tip=", ".join(f for f in facts if f))
        folder = Cell(crumbs(target.parent), icon="folder", tip=str(target.parent))
        if r.status == "success" and r.can_undo:
            last = Cell(actions=[Action(lambda op_id=r.operation_id: self._undo_operation(op_id), "rotate-ccw", "Undo move")])
        elif r.status == "undone":
            last = Cell("Undone", color=ui.COLOR_TEXT_MUTED)
            folder.text = f"Moved back to {crumbs(target.parent)}"
        else:
            last = Cell(words(r.status), color=ui.COLOR_ERROR if r.status == "failed" else ui.COLOR_TEXT_MUTED)
            if r.error_message:
                folder.sub, folder.sub_color = r.error_message, ui.COLOR_ERROR
        return Row(r.operation_id, [Cell(f"{when:%H:%M}" if when else "", tip=f"{when:%H:%M:%S}" if when else ""), name, folder, last])

    def _show_older(self):
        self._history_limit += _STEP
        self._refresh_history_list()

    def _undo_operation(self, op_id: str):
        record = self.history_manager.get_record(op_id)
        if op_id in self._undoing or record is None:
            return
        self._undoing.add(op_id)

        def worker():  # a move between drives copies the file, which must not freeze the window
            try:
                success, message = self.engine.undo(op_id)
            except Exception as exc:
                success, message = False, str(exc)
            self._post(self._on_undone, op_id, record, success, message)
        threading.Thread(target=worker, daemon=True).start()

    def _on_undone(self, op_id: str, record, success: bool, message: str):
        self._undoing.discard(op_id)
        name = Path(record.destination_path).name
        if success:
            restored = Path(self.history_manager.get_record(op_id).destination_path)
            self._add_event("Undone", "neutral", name, f"Moved back to {crumbs(restored)}")
            wanted = Path(record.original_path).name
            self._toast(f"{restored.name} is back in {crumbs(restored.parent)}" + (
                f". {wanted} was taken, so it has a new name" if restored.name != wanted else ""))
        else:
            self._add_event("Error", "error", name, message)
            self._toast(f"{name} could not be moved back. {message}", error=True)
        self._refresh_page()
