"""Overview: today's numbers, recent files, and the details of the selected one."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app import ui_kit as ui
from app.proposals import APPROVED, EXECUTING, FAILED, PENDING
from app.screens.common import NONE, Stats, crumbs, day_name, local_time, plural, short_time, why_review
from app.ui_table import Cell, Column, ListPanel, Row

_TABS = ["All files", "Organized", "Needs review"]
_TYPES = {
    "All files": None,
    "PDF files": {".pdf"},
    "Documents": {".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".ppt", ".pptx", ".odp"},
    "Spreadsheets": {".xls", ".xlsx", ".ods", ".csv"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic"},
}
_STATES = {
    "organized": ("Organized", ui.COLOR_SUCCESS_DOT),
    "undone": ("Undone", ui.COLOR_DISABLED),
    PENDING: ("Review", ui.COLOR_REVIEW_DOT),
    APPROVED: ("Approved", ui.COLOR_REVIEW_DOT),
    EXECUTING: ("Moving", ui.COLOR_REVIEW_DOT),
    FAILED: ("Failed", ui.COLOR_ERROR),
}
_MAX_ROWS = 200


@dataclass
class FileEntry:
    """One file on the Overview: a finished move from the history, or a file waiting for review."""
    key: str
    state: str
    original: str
    name: str
    folder: Path | None
    when: datetime | None
    confidence: float | None


class OverviewScreen:
    def _create_overview_frame(self):
        frame, actions = self._page("Overview", "Files are organized locally on this computer.")
        ui.Button(actions, "Edit rules", self.show_rules, icon="sliders-horizontal").pack(side="left", padx=(0, 12))
        self._review_button(actions).pack(side="left")

        area = ui.ScrollArea(frame)
        area.grid(row=2, column=0, sticky="nsew")
        frame.grid_rowconfigure(2, weight=1)
        self._overview_area, body = area, area.inner
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(2, weight=1)
        self._stats = Stats(body, 4)
        self._stats.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._tabs = ui.Choices(body, _TABS, lambda _v: self._refresh_overview(to_top=True))
        self._tabs.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 19))

        self._files = ListPanel(body, [Column("File", 140, 1), Column("Folder", 106), Column("Status", 114), Column("Time", 66)],
                                "Recent files", " ", on_select=self._select_file, on_open=self._open_file, margin=4)
        self._type_filter = ui.Dropdown(self._files.top, list(_TYPES), lambda _v: self._refresh_overview(to_top=True), width=116)
        self._type_filter.grid(row=0, column=1, rowspan=2)
        self._files.grid(row=2, column=0, sticky="new", pady=(0, 20))

        self._side = ui.row(body)
        self._side.grid_columnconfigure(0, weight=1)
        self._details = ui.panel(self._side)
        self._details.grid(row=0, column=0, sticky="ew")
        self._details.grid_columnconfigure(1, weight=1)
        self._build_details()
        self._waiting = ListPanel(self._side, [Column("", 120, 1), Column("", 20, align="right")], "Needs review", " ",
                                  empty=("Nothing to review", "Files SortSense is unsure about are listed here."),
                                  header=0, row_height=48, on_select=self._open_review)
        self._waiting.grid(row=1, column=0, sticky="ew", pady=(16, 20))

        self._entries: list[FileEntry] = []
        self._selected_file = None
        self._stacked = None
        frame.bind("<Configure>", lambda _e: self._lay_out_overview())
        return frame

    def _build_details(self):
        ui.Text(self._details, "Move details", "heading").grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(12, 6))
        self._detail_values = {}
        for i, name in enumerate(("Original name", "New name", "Destination", "Confidence")):
            title = ui.Text(self._details, name, "body", ui.COLOR_TEXT_SOFT)
            title.grid(row=2 * i + 1, column=0, sticky="nw", padx=(16, 14), pady=(6, 5))
            value = ui.Text(self._details, NONE)
            value.grid(row=2 * i + 1, column=1, sticky="ew", padx=(0, 10), pady=(6, 5))
            ui.line(self._details).grid(row=2 * i + 2, column=0, columnspan=2, sticky="ew", padx=(16, 12))
            self._detail_values[name] = (title, value)
        self._detail_action = ui.Button(self._details, "Undo move", self._run_detail_action, "ghost", "rotate-ccw")
        self._detail_action.grid(row=9, column=0, columnspan=2, sticky="w", padx=(10, 0), pady=(4, 8))

    def _lay_out_overview(self):
        """Inspector beside the table, or below it when the table would become too narrow."""
        frame = self.frames.get("Overview") if hasattr(self, "frames") else None
        if frame is None or frame.winfo_width() <= 1:
            return
        scale = self._get_window_scaling()
        width = frame.winfo_width() / scale
        stacked = width - 296 < 510
        if (stacked, scale) != self._stacked:
            self._stacked = stacked, scale
            self._overview_area.inner.grid_columnconfigure(1, minsize=0 if stacked else round(296 * scale))
            if stacked:
                self._side.grid(row=3, column=0, columnspan=2, sticky="ew")
                self._files.grid(row=2, column=0, columnspan=2, sticky="new", pady=(0, 16))
                self._overview_area.inner.grid_rowconfigure(2, weight=0)
            else:
                self._side.grid(row=2, column=1, columnspan=1, sticky="new", padx=(16, 0))
                self._files.grid(row=2, column=0, columnspan=1, sticky="new", pady=(0, 20))
                self._overview_area.inner.grid_rowconfigure(2, weight=1)
        # The list scrolls by itself; it never gets smaller than five rows
        above = 153 - 48 + 88 + 12 + 40 + 19 + 60
        room = frame.winfo_height() / scale - above - 24
        self._files.table.set_max_height(int(max(34 + 5 * 44, 34 + 7 * 44 if stacked else room)))

    # -- data --------------------------------------------------------------------
    def _all_files(self) -> list[FileEntry]:
        entries = []
        for p in self._open_proposals():
            entries.append(FileEntry(f"p{p.id}", p.status, p.original_name, p.proposed_name, p.destination_dir,
                                     self._arrived(p), p.confidence))
        for r in self.history_manager.get_history():
            if r.status == "failed":
                continue
            destination = Path(r.destination_path)
            entries.append(FileEntry(f"r{r.operation_id}", "organized" if r.status == "success" else "undone",
                                     Path(r.original_path).name, destination.name, destination.parent,
                                     local_time(r.timestamp), r.confidence))
        # Without a readable date last. Not with a made-up early date: Windows cannot convert those.
        entries.sort(key=lambda e: e.when.timestamp() if e.when else 0, reverse=True)
        return entries

    def _refresh_overview(self, to_top: bool = False):
        everything = self._all_files()
        waiting = [e for e in everything if e.key[0] == "p"]
        organized = [e for e in everything if e.state == "organized"]
        self._show_numbers(everything, waiting, organized)

        tab, types = self._tabs.get(), _TYPES[self._type_filter.value]
        shown = organized if tab == "Organized" else waiting if tab == "Needs review" else everything
        shown = [e for e in shown if self._matches(e.name, e.original)
                 and (types is None or Path(e.original).suffix.lower() in types)]
        total = len(shown)
        self._entries = shown = shown[:_MAX_ROWS]
        self._files.title.configure(text={"All files": "Recent files"}.get(tab, tab))
        hint = f"Showing {plural(len(shown))}, most recent first"
        if total > len(shown):
            hint = f"Showing {len(shown)} of {total} files, most recent first"
        if tab == "Organized":
            hint += f". {len(organized)} in total"
        self._files.hint.configure(text=hint if total else "No files to show")

        rows = []
        for e in shown:
            text, dot = _STATES[e.state]
            pending = e.key[0] == "p"
            name, sub = (e.original, "") if pending else (e.name, f"From: {e.original}" if e.original != e.name else "")
            rows.append(Row(e.key, [
                Cell(name, sub, icon=ui.file_icon(name), strong=True),
                Cell(NONE if e.folder is None or e.state == "undone" else e.folder.name or str(e.folder),
                     tip=crumbs(e.folder) if e.folder and e.state != "undone" else ""),
                Cell(text, dot=dot),
                Cell(short_time(e.when), tip=f"{day_name(e.when)}, {e.when:%H:%M:%S}" if e.when else ""),
            ]))
        keys = [e.key for e in shown]
        if self._selected_file not in keys:
            self._selected_file = keys[0] if keys else None
        filtered = bool(self._search_text() or types or tab != "All files")
        self._files.set_rows(rows, self._selected_file, empty=(
            ("No matching files", "Try another name, file type or tab.") if filtered and everything else
            ("No files yet", f"New files in {self._watched_name()} appear here as soon as they arrive.")))
        if to_top:
            self._files.table.to_top()
        self._show_details()

        self._waiting.hint.configure(text=f"{plural(len(waiting))} need{'s' if len(waiting) == 1 else ''} your review")
        self._waiting.set_rows([
            Row(p.id, [Cell(p.original_name, why_review(p)[0], icon=ui.file_icon(p.original_name), strong=True),
                       Cell(icon="chevron-right", icon_size=16)])
            for p in self._open_proposals()[:4]])

    def _show_numbers(self, everything, waiting, organized):
        today = datetime.now().date()
        new = [e for e in everything if e.when and e.when.date() == today]
        done = sum(e.state == "organized" for e in new)
        left = sum(e.key[0] == "p" for e in new)
        detected = len(new) + len(self._ignored_today)

        def share(count: int) -> str:
            return f"{count / detected:.0%} of detected files" if detected else "None today"

        rules = len(self.rule_manager.get_all_rules(include_disabled=False))
        self._stats.set(
            ("Detected today", str(detected), "New or changed files", ui.COLOR_TEXT_SOFT),
            ("Organized today", str(done), share(done), ui.COLOR_SUCCESS if done else ui.COLOR_TEXT_SOFT),
            ("Needs review", str(len(waiting)),
             "Nothing is waiting" if not waiting else share(left) if left == len(waiting) else "Includes earlier days",
             ui.COLOR_REVIEW if waiting else ui.COLOR_TEXT_SOFT),
            ("Active rules", str(rules), "Auto-organization rules", ui.COLOR_TEXT_SOFT))

    # -- inspector ---------------------------------------------------------------
    def _selected_entry(self) -> FileEntry | None:
        return next((e for e in self._entries if e.key == self._selected_file), None)

    def _select_file(self, key):
        self._selected_file = key
        self._show_details()

    def _show_details(self):
        e = self._selected_entry()
        pending = e is not None and e.key[0] == "p"
        self._detail_values["New name"][0].configure(text="Suggested name" if pending else "New name")
        values = (NONE,) * 4 if e is None else (
            e.original,
            e.name if pending or e.name != e.original else "Not renamed",
            ("Moved back" if e.state == "undone" else crumbs(e.folder) if e.folder else "Not chosen yet"),
            f"{e.confidence:.0%}" if e.confidence is not None else "Not recorded")
        for (_, widget), value in zip(self._detail_values.values(), values):
            widget.configure(text=value)
        if pending:
            self._detail_action.set(text="Open in review queue", icon="arrow-right", enabled=True)
        else:
            self._detail_action.set(text="Undo move", icon="rotate-ccw", enabled=e is not None and e.state == "organized")

    def _run_detail_action(self):
        e = self._selected_entry()
        if e is None:
            return
        if e.key[0] == "p":
            self._open_review(int(e.key[1:]))
        else:
            self._undo_operation(e.key[1:])

    def _open_file(self, key):
        self._select_file(key)
        if str(key)[0] == "p":
            self._run_detail_action()

    def _open_review(self, pid: int):
        self._selected_review = pid
        self.show_review()
