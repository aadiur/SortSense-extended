"""Preview plan: compare a whole batch of proposed moves before any of them happens."""

import threading
from pathlib import Path
from tkinter import filedialog

from app import ui_kit as ui
from app.config import settings
from app.intent import OrganizationPlanItem, PlanItemStatus
from app.screens.common import Stats, crumbs, plural, words
from app.ui_table import Action, Cell, Column, ListPanel, Row

_DONE = (PlanItemStatus.EXECUTED, PlanItemStatus.UNDONE)


class PreviewScreen:
    def _create_preview_frame(self):
        frame, actions = self._page("Preview plan", "Review and confirm the proposed moves for the detected files.", crumb="plan")
        self._plan_approve_all = ui.Button(actions, "Approve all", self._approve_all_plan_items, icon="check")
        self._plan_approve_all.pack(side="left", padx=(0, 12))
        self._plan_cancel = ui.Button(actions, "Cancel plan", self._clear_plan)
        self._plan_cancel.pack(side="left", padx=(0, 12))
        self._plan_execute = ui.Button(actions, "Execute approved batch", self._execute_plan_batch, "primary",
                                       tip="Moves the approved files")
        self._plan_execute.pack(side="left")

        self._plan_stats = Stats(frame, 2)
        self._plan_stats.grid(row=2, column=0, sticky="ew")
        ui.line(frame).grid(row=3, column=0, sticky="ew", pady=(20, 9))

        bar = ui.row(frame)
        bar.grid(row=4, column=0, sticky="ew", pady=(0, 14))
        bar.grid_columnconfigure(0, weight=1)
        ui.Text(bar, "Proposed moves", "heading").grid(row=0, column=0, sticky="w")
        self._plan_summary_label = ui.Text(bar, "", "label", ui.COLOR_TEXT_SOFT)
        self._plan_summary_label.grid(row=1, column=0, sticky="ew")
        self._plan_note = ""
        self._plan_note_error = False
        # The same three actions as in each row, for the selected row
        self._plan_tools = [
            ui.Button(bar, "Edit target", lambda: self._on_selected(self._edit_item_destination), "ghost", "pencil",
                      tip="Choose another folder for the selected file"),
            ui.Button(bar, "Reject", lambda: self._on_selected(self._reject_plan_item), "ghost", "x",
                      icon_color=ui.COLOR_ERROR, tip="Leave the selected file where it is"),
            ui.Button(bar, "Approve", lambda: self._on_selected(self._approve_plan_item), "ghost", "check",
                      icon_color=ui.COLOR_SUCCESS_DOT, tip="Approve the selected file. It moves when you execute the batch"),
        ]
        for i, tool in enumerate(self._plan_tools):
            tool.grid(row=0, column=i + 1, rowspan=2, padx=(4, 0))

        self._plan_list = ListPanel(
            frame, [Column("Original", 150, 3), Column("New name", 170, 4), Column("Target folder", 180, 4), Column("Actions", 112)],
            empty=("Nothing to preview", "Write an instruction on the Rules screen and generate a preview plan."),
            on_select=self._select_plan_item, dividers=True, inset=14)
        self._plan_list.grid(row=5, column=0, sticky="new", pady=(0, 24))
        frame.grid_rowconfigure(5, weight=1)
        self._selected_item = None
        return frame

    def _plan_message(self, text: str, error: bool = False):
        self._plan_note, self._plan_note_error = text, error

    def _refresh_preview_list(self):
        plan = self._current_plan
        items = plan.items if plan else []
        count = {s: sum(it.status == s for it in items) for s in PlanItemStatus}
        proposed, approved = count[PlanItemStatus.PROPOSED], count[PlanItemStatus.APPROVED]
        self._plan_stats.set(("Proposed", str(proposed), "Files with proposed changes", ui.COLOR_TEXT_SOFT),
                             ("Approved", str(approved), "Files ready to execute", ui.COLOR_TEXT_SOFT))
        summary = [f"{plural(len(items))} in this batch" if items else "No active plan"]
        summary += [f"{count[s]} {name}" for s, name in ((PlanItemStatus.REJECTED, "rejected"), (PlanItemStatus.EXECUTED, "moved"),
                                                         (PlanItemStatus.FAILED, "failed")) if count[s]]
        text = ", ".join(summary)
        self._plan_summary_label.configure(text=f"{text}. {self._plan_note}" if self._plan_note else text,
                                           text_color=ui.COLOR_ERROR if self._plan_note_error and self._plan_note else ui.COLOR_TEXT_SOFT)
        self._plan_execute.set(enabled=bool(approved))
        self._plan_approve_all.set(enabled=any(it.status not in _DONE and it.status != PlanItemStatus.APPROVED for it in items))
        self._plan_cancel.set(enabled=plan is not None)

        shown = [it for it in items if self._matches(it.original_filename, it.proposed_filename)]
        ids = [it.item_id for it in shown]
        if self._selected_item not in ids:
            self._selected_item = ids[0] if ids else None
        rows = []
        for it in shown:
            name = Cell(it.original_filename, icon=ui.file_icon(it.original_filename), strong=True,
                        tip=", ".join(f for f in (words(it.detected_document_type), it.detected_subject, it.detected_academic_year,
                                                  f"{it.confidence:.0%} sure") if f))
            if it.confidence < settings.confidence_threshold:
                name.sub, name.sub_icon, name.sub_color = f"Low confidence ({it.confidence:.0%})", "triangle-alert", ui.COLOR_REVIEW
            target = Cell(crumbs(it.proposed_destination), icon="folder", tip=str(it.proposed_destination))
            if it.error_message:
                target.sub, target.sub_color = it.error_message, ui.COLOR_ERROR
            elif it.warnings:
                target.sub, target.sub_color = "; ".join(it.warnings), ui.COLOR_REVIEW
            if it.status in _DONE:
                last = Cell("Moved", dot=ui.COLOR_SUCCESS_DOT)
            else:
                last = Cell(actions=[
                    Action(lambda it=it: self._edit_item_destination(it), "pencil", tip="Edit target"),
                    Action(lambda it=it: self._reject_plan_item(it), "x", tip="Reject", color=ui.COLOR_ERROR,
                           active=ui.COLOR_ERROR if it.status == PlanItemStatus.REJECTED else None),
                    Action(lambda it=it: self._approve_plan_item(it), "check", tip="Approve", color=ui.COLOR_SUCCESS_DOT,
                           active=ui.COLOR_SUCCESS_DOT if it.status == PlanItemStatus.APPROVED else None)])
            rows.append(Row(it.item_id, [name, Cell(it.proposed_filename), target, last]))
        self._plan_list.set_rows(rows, self._selected_item, empty=(
            ("No matching files", "No file in this plan has this name.") if items else
            ("Nothing to preview", "Write an instruction on the Rules screen and generate a preview plan.")))
        self._show_plan_tools()

    def _item(self, item_id) -> OrganizationPlanItem | None:
        return next((it for it in self._current_plan.items if it.item_id == item_id), None) if self._current_plan else None

    def _select_plan_item(self, item_id):
        self._selected_item = item_id
        self._show_plan_tools()

    def _show_plan_tools(self):
        item = self._item(self._selected_item)
        for tool in self._plan_tools:
            tool.set(enabled=item is not None and item.status not in _DONE)

    def _on_selected(self, action):
        item = self._item(self._selected_item)
        if item is not None and item.status not in _DONE:
            action(item)

    # -- decisions ---------------------------------------------------------------
    def _approve_plan_item(self, item: OrganizationPlanItem):
        item.status = PlanItemStatus.APPROVED
        self._refresh_preview_list()

    def _reject_plan_item(self, item: OrganizationPlanItem):
        item.status = PlanItemStatus.REJECTED
        self._refresh_preview_list()

    def _edit_item_destination(self, item: OrganizationPlanItem):
        new_dir = filedialog.askdirectory(title=f"New destination for {item.original_filename}")
        if new_dir:
            item.proposed_destination = Path(new_dir)
            self._refresh_preview_list()

    def _approve_all_plan_items(self):
        if self._current_plan:
            for it in self._current_plan.items:
                if it.status not in _DONE:
                    it.status = PlanItemStatus.APPROVED
            self._refresh_preview_list()

    def _clear_plan(self):
        self._current_plan = None
        self._plan_note = ""
        self._refresh_preview_list()

    def _execute_plan_batch(self):
        plan = self._current_plan
        if not plan or not plan.approved_count:
            return
        targets = [it for it in plan.items if it.status == PlanItemStatus.APPROVED]
        for it in targets:
            it.error_message = None
        self._plan_execute.set(enabled=False)

        def worker():
            s_cnt, f_cnt, errs = self.executor.execute_plan(plan, only_approved=True)
            self._post(self._on_batch_executed, targets, s_cnt, f_cnt, errs)

        threading.Thread(target=worker, daemon=True).start()

    def _on_batch_executed(self, targets: list, success_cnt: int, fail_cnt: int, errors: list[str]):
        moved = set()
        for it in targets:
            if it.status == PlanItemStatus.EXECUTED:
                moved.add(it.original_path)
                self._log_move(it.original_filename, it.executed_destination)
        for err in errors:
            self._log_raw(f"ERROR: {err}")
        # The same files may also have been waiting in the review queue
        for p in self._open_proposals():
            if p.source_path in moved:
                self.proposals.remove(p.id)
        self.engine.save_queue()
        self._update_counters()
        if fail_cnt:
            self._plan_message(f"{plural(fail_cnt)} could not be moved. The reason is shown in the list.", error=True)
            self._refresh_preview_list()
        else:
            self._plan_message("")
            self.show_history()
            self._toast(f"Moved {plural(success_cnt)}")
