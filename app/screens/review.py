"""Review queue: files SortSense is unsure about, with one editor for the selected file."""

import threading
from pathlib import Path
from tkinter import filedialog

from app import ui_kit as ui
from app.proposals import APPROVED, EXECUTED, EXECUTING, FAILED, PENDING
from app.screens.common import crumbs, day_name, file_size, plural, why_review
from app.ui_table import Cell, Column, ListPanel, Row

_APPROVAL_NOTE = "Approval does not move files. Files are only moved or renamed when you execute the approved changes."
_SORTS = ["Newest", "Oldest", "Name", "Least sure"]


class ReviewScreen:
    def _create_review_frame(self):
        frame, actions = self._page("Review queue", "Review files that need your decision before they can be organized.",
                                    crumb="folder")
        self._approve_all_button = ui.Button(actions, "Approve all ready", self._approve_all_proposals)
        self._approve_all_button.pack(side="left", padx=(0, 12))
        self._review_execute = ui.Button(actions, "Execute approved", self._execute_approved_proposals, "primary",
                                         tip="Moves the approved files")
        self._review_execute.pack(side="left")

        # Answers the last click; explains the two steps until there is something to say
        self._review_status = ui.Text(frame, _APPROVAL_NOTE, "label", ui.COLOR_TEXT_SOFT, icon="info")
        self._review_status.grid(row=2, column=0, sticky="ew", padx=(2, 0))
        ui.line(frame).grid(row=3, column=0, sticky="ew", pady=(10, 19))

        body = ui.row(frame)
        body.grid(row=4, column=0, sticky="nsew", pady=(0, 24))
        frame.grid_rowconfigure(4, weight=1)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=36, uniform="review")
        body.grid_columnconfigure(1, weight=64, uniform="review")

        self._queue = ListPanel(body, [Column("", 120, 1), Column("", 50, align="right")], "Queue",
                                empty=("Nothing to review", "Files SortSense is unsure about wait here for you."),
                                header=0, row_height=54, on_select=self._select_review, outline_selected=True, inset=18)
        self._queue.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self._sort = ui.Dropdown(self._queue.top, _SORTS, lambda _v: self._refresh_review_queue(), None, "Sort: ", "ghost")
        self._sort.grid(row=0, column=1, padx=(0, 0))
        self._queue.top.grid_configure(pady=(4, 4), padx=(12, 6))

        editor = ui.panel(body)
        editor.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        editor.grid_columnconfigure(0, weight=1)
        editor.grid_rowconfigure(0, weight=1)
        self._editor_area = ui.ScrollArea(editor, ui.COLOR_PANEL)
        self._editor_area.grid(row=0, column=0, sticky="nsew", padx=2, pady=(2, 0))
        self._build_editor(self._editor_area.inner)
        self._editor_foot = ui.row(editor)
        self._editor_foot.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 14))
        ui.line(self._editor_foot).pack(fill="x", pady=(0, 13))
        self._approve_button = ui.Button(self._editor_foot, "Approve", self._approve_selected, "primary", width=96)
        self._approve_button.pack(side="right")
        self._reject_button = ui.Button(self._editor_foot, "Reject", self._reject_selected, width=92,
                                        tip="Leaves the file where it is")
        self._reject_button.pack(side="right", padx=(0, 12))
        self._selected_review = None
        self._shown_review = None
        return frame

    def _build_editor(self, body):
        body.grid_columnconfigure(0, weight=1)
        self._editor_empty = ui.Text(body, "Select a file to review it.", "body", ui.COLOR_TEXT_SOFT)
        self._editor = ui.row(body)
        self._editor.grid_columnconfigure(0, weight=1)

        head = ui.row(self._editor)
        head.grid(row=0, column=0, sticky="ew", pady=(14, 14))
        head.grid_columnconfigure(1, weight=1)
        self._editor_icon = ui.Icon(head, "file", size=32)
        self._editor_icon.grid(row=0, column=0, rowspan=2, padx=(0, 12))
        self._editor_name = ui.Text(head, "", "title")
        self._editor_name.grid(row=0, column=1, sticky="ew")
        self._editor_facts = ui.Text(head, "", "label", ui.COLOR_TEXT_SOFT)
        self._editor_facts.grid(row=1, column=1, sticky="ew", pady=(2, 0))
        ui.line(self._editor).grid(row=1, column=0, sticky="ew", pady=(0, 13))

        ui.Text(self._editor, "Why it needs review", "strong").grid(row=2, column=0, sticky="w")
        self._editor_reason = ui.Text(self._editor, "")
        self._editor_reason.grid(row=3, column=0, sticky="ew", pady=(6, 24))

        ui.Text(self._editor, "Suggested name", "strong").grid(row=4, column=0, sticky="w", pady=(0, 6))
        box, self._name_entry = ui.field(self._editor)
        box.grid(row=5, column=0, sticky="ew", pady=(0, 20))
        self._name_entry.bind("<FocusOut>", lambda _e: self._name_edited(), add="+")
        self._name_entry.bind("<Return>", lambda _e: self._name_edited())

        ui.Text(self._editor, "Destination", "strong").grid(row=6, column=0, sticky="w", pady=(0, 6))
        place = ui.row(self._editor)
        place.grid(row=7, column=0, sticky="ew", pady=(0, 16))
        place.grid_columnconfigure(0, weight=1)
        shown = ui.panel(place, color=ui.COLOR_HOVER, radius=ui.RADIUS_CONTROL)
        shown.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        shown.grid_columnconfigure(0, weight=1)
        self._editor_folder = ui.Text(shown, "", icon="folder")
        self._editor_folder.grid(row=0, column=0, sticky="ew", padx=12, pady=7)
        ui.Button(place, "Choose folder…", lambda: self._choose_proposal_folder(self._selected_review)).grid(row=0, column=1, sticky="n")

    # -- queue -------------------------------------------------------------------
    def _open_proposals(self):
        """Files waiting for a decision or for execution, newest first."""
        found = [p for p in self.proposals.items() if p.status in (PENDING, APPROVED, EXECUTING, FAILED)]
        return sorted(found, key=lambda p: (self._arrived(p), p.id), reverse=True)

    def _refresh_review_queue(self):
        self._keep_name()
        items = self._open_proposals()
        ready = sum(p.status == PENDING and p.destination_dir is not None for p in items)
        approved = sum(p.status == APPROVED for p in items)
        self._approve_all_button.set(text=f"Approve all ready ({ready})", enabled=bool(items))
        self._review_execute.set(text=f"Execute approved ({approved})" if approved else "Execute approved", enabled=bool(approved))
        self._queue.title.configure(text=f"Queue ({len(items)})")

        order = self._sort.value
        if order == "Oldest":
            items.reverse()
        elif order == "Name":
            items.sort(key=lambda p: p.original_name.lower())
        elif order == "Least sure":
            items.sort(key=lambda p: p.confidence)
        shown = [p for p in items if self._matches(p.original_name, p.proposed_name)]
        ids = [p.id for p in shown]
        if self._selected_review not in ids:
            self._selected_review = ids[0] if ids else None
        rows = []
        for p in shown:
            sub, color = why_review(p)[0], ui.COLOR_TEXT_SOFT
            if p.status == APPROVED:
                sub, color = "Approved, not moved yet", ui.COLOR_SUCCESS
            elif p.status == FAILED:
                color = ui.COLOR_ERROR
            elif p.status == EXECUTING:
                sub = "Moving…"
            rows.append(Row(p.id, [Cell(p.original_name, sub, icon=ui.file_icon(p.original_name), icon_size=20, strong=True,
                                        sub_color=color), Cell(f"{p.confidence:.0%}", tip="How sure SortSense is")]))
        self._queue.set_rows(rows, self._selected_review, empty=(
            ("No matching files", "No file in the queue has this name.") if items else
            ("Nothing to review", "Files SortSense is unsure about wait here for you.")))
        self._show_editor()

    def _select_review(self, pid: int):
        if pid != self._selected_review:
            self._keep_name()
            self._selected_review = pid
            self._show_editor()

    def _show_editor(self):
        p = self.proposals.get(self._selected_review) if self._selected_review is not None else None
        if p is None:
            self._shown_review, self._name_entries = None, {}
            self._editor.grid_forget()
            self._editor_foot.grid_remove()
            self._editor_empty.grid(row=0, column=0, sticky="ew", padx=14, pady=16)
            return
        self._editor_empty.grid_forget()
        self._editor.grid(row=0, column=0, sticky="ew", padx=(12, 11))
        self._editor_foot.grid()
        when = self._arrived(p)
        self._editor_icon.set(ui.file_icon(p.original_name))
        self._editor_name.configure(text=p.original_name)
        self._editor_facts.configure(text=f"From: {crumbs(p.source_path.parent)}   •   Size: {file_size(p.source_path)}   •   "
                                          f"Detected {day_name(when).replace('Today', 'today').replace('Yesterday', 'yesterday')} {when:%H:%M}")
        self._editor_reason.configure(text=why_review(p)[1], text_color=ui.COLOR_ERROR if p.error else ui.COLOR_TEXT)
        if self._shown_review != p.id or self._name_entry.get() != p.proposed_name:
            self._set_entry(self._name_entry, p.proposed_name)
        self._shown_review, self._name_entries = p.id, {p.id: self._name_entry}
        self._editor_folder.configure(text=crumbs(p.destination_dir) if p.destination_dir else "No folder chosen yet",
                                      text_color=ui.COLOR_TEXT if p.destination_dir else ui.COLOR_TEXT_MUTED)
        busy = p.status == EXECUTING
        self._approve_button.set(text="Approved" if p.status == APPROVED else "Approve", enabled=p.status in (PENDING, FAILED))
        self._reject_button.set(enabled=not busy)

    def _review_message(self, text: str, error: bool = False):
        """Tell the user, on the Review queue itself, what their last click did."""
        self._review_status.configure(text=text, text_color=ui.COLOR_ERROR if error else ui.COLOR_SUCCESS)
        self._log_raw(f"[Review] {text}")

    # -- editing -----------------------------------------------------------------
    def _name_edited(self):
        """The name field was left: store the name, or say why it cannot be used."""
        p = self.proposals.get(self._shown_review) if self._shown_review is not None else None
        if p is not None and p.status in (PENDING, APPROVED, FAILED) and self._name_entry.get() != p.proposed_name:
            if self._commit_name(p.id):
                self._set_entry(self._name_entry, p.proposed_name)

    def _keep_name(self):
        """Store a name that is still being typed before the list is drawn again."""
        p = self.proposals.get(self._shown_review) if self._shown_review is not None else None
        if p is not None and p.status in (PENDING, APPROVED, FAILED):
            try:
                self.proposals.set_name(p.id, self._name_entry.get())
            except (KeyError, ValueError):
                pass

    def _commit_name(self, pid: int) -> bool:
        """Store the name typed in the editor. False if it is not usable."""
        entry = getattr(self, "_name_entries", {}).get(pid)
        if entry is not None:
            try:
                self.proposals.set_name(pid, entry.get())
            except (KeyError, ValueError) as exc:
                self._review_message(f"Name not accepted: {exc}", error=True)
                return False
        return True

    def _choose_proposal_folder(self, pid: int):
        p = self.proposals.get(pid)
        if p is None:
            return
        initial = str(p.destination_dir) if p.destination_dir and Path(p.destination_dir).exists() else str(Path.home())
        chosen = filedialog.askdirectory(title=f"Where should '{p.original_name}' go?", initialdir=initial)
        if not chosen:
            return  # cancelled: change nothing
        try:
            self.proposals.set_destination(pid, chosen)
        except (KeyError, ValueError) as exc:
            self._review_message(f"Folder not accepted: {exc}", error=True)
        self._refresh_review_queue()

    # -- decisions ---------------------------------------------------------------
    def _approve_selected(self):
        if self._selected_review is not None:
            self._approve_proposal(self._selected_review)

    def _reject_selected(self):
        if self._selected_review is not None:
            self._reject_proposal(self._selected_review)

    def _approve_proposal(self, pid: int):
        if not self._commit_name(pid):
            return  # keep the editor as it is, so the name can be corrected
        try:
            p = self.proposals.approve(pid)
        except (KeyError, ValueError) as exc:
            self._review_message(f"Not approved: {exc}", error=True)
        else:
            self._review_message(f"Approved {p.original_name}. Click Execute approved to move it.")
        self._update_counters()
        self._refresh_review_queue()

    def _reject_proposal(self, pid: int):
        try:
            p = self.proposals.reject(pid)
        except (KeyError, ValueError) as exc:
            self._review_message(f"Not rejected: {exc}", error=True)
        else:
            self._ignored(p.source_path)
            self._review_message(f"Rejected {p.original_name}. It stays where it is.")
        self.engine.save_queue()
        self._update_counters()
        self._refresh_review_queue()

    def _approve_all_proposals(self):
        """Approve every pending suggestion that has a destination (the user still moves them)."""
        pending = self.proposals.items(PENDING)
        named = [p for p in pending if self._commit_name(p.id)]
        ready = [p.id for p in named if p.destination_dir is not None]
        done, errors = self.proposals.approve_many(ready)
        for err in errors.values():
            self._log_raw(f"[Review] {err}\n")
        no_folder = sum(p.destination_dir is None for p in named)
        problems = [f"{n} {what}" for n, what in (
            (no_folder, "still need a folder"),
            (len(pending) - len(named), "have a name that cannot be used"),
            (len(errors), "could not be approved"),
        ) if n]
        self._review_message("; ".join([f"Approved {len(done)} file(s)", *problems]) + ".", error=bool(problems))
        self._update_counters()
        self._refresh_review_queue()

    def _execute_approved_proposals(self):
        targets = self.proposals.items(APPROVED)
        if not targets:
            self._review_message("Nothing is approved yet. Approve a file first.", error=True)
            return
        self._keep_name()

        def worker():
            ok, bad, errs = self.proposals.execute_approved([p.id for p in targets])
            self.engine.save_queue()
            self._post(self._on_proposals_executed, targets, ok, bad, errs)
        threading.Thread(target=worker, daemon=True).start()
        self._refresh_review_queue()

    def _on_proposals_executed(self, targets: list, ok: int, bad: int, errors: list[str]):
        for p in targets:
            if p.status == EXECUTED and p.executed_path:
                self._log_move(p.original_name, p.executed_path)
        for err in errors:
            self._log_raw(f"ERROR: {err}")
        self._update_counters()
        self._refresh_review_queue()
        self._review_message(f"Moved {plural(ok)}" + (f". {plural(bad)} could not be moved; open them to see why." if bad else "."),
                             error=bool(bad))
