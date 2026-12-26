"""Rules: describe how files should be organized, save it as a rule, or preview it."""

import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from app import ui_kit as ui
from app.config import settings
from app.intent import OrganizationMode
from app.pipeline import SUPPORTED_EXTS as _SUPPORTED_EXTS
from app.screens.common import plural, words
from app.ui_table import Action, Cell, Column, ListPanel, Row

_MODES = {
    "Hybrid": "Uses the folder you choose and lets rules or the document type organize its subfolders.",
    "AI-directed": "Chooses folders from each document's type, subject and date.",
    "Manual destination": "Puts everything straight into the destination folder you choose.",
}


class RulesScreen:
    def _create_rules_frame(self):
        frame, _ = self._page("Rules", "Create and manage rules that organize files automatically.")
        area = ui.ScrollArea(frame)
        area.grid(row=2, column=0, sticky="nsew")
        frame.grid_rowconfigure(2, weight=1)
        body = area.inner
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(1, weight=1)

        form = ui.panel(body)
        form.grid(row=0, column=0, sticky="ew")
        form.grid_columnconfigure(1, weight=1)

        def title(at: int, text: str):
            ui.Text(form, text, "strong").grid(row=at, column=0, sticky="w", padx=(18, 40), pady=9)

        title(0, "Mode")
        ui.Choices(form, list(_MODES), lambda _v: None, "radio", self._intent_mode_var, _MODES).grid(
            row=0, column=1, columnspan=2, sticky="w", pady=(15, 12))
        title(1, "Instruction")
        box, self.instruction_entry = ui.field(form, textvariable=self._instruction_var)
        box.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, 18), pady=9)
        title(2, "Destination")
        box, self.manual_dest_entry = ui.field(form, textvariable=self._manual_dest_var)
        box.grid(row=2, column=1, sticky="ew", pady=9)
        ui.Button(form, "Browse", self.browse_manual_destination, width=92).grid(row=2, column=2, padx=(12, 18), pady=9)
        ui.line(form).grid(row=3, column=0, columnspan=3, sticky="ew", padx=18, pady=(12, 14))
        actions = ui.row(form)
        actions.grid(row=4, column=0, columnspan=3, sticky="ew", padx=(18, 16), pady=(0, 15))
        actions.grid_columnconfigure(1, weight=1)
        ui.Button(actions, "Save as reusable rule", self._save_rule_from_ui).grid(row=0, column=0)
        self._rule_status = ui.Text(actions, "", "label", ui.COLOR_TEXT_SOFT)
        self._rule_status.grid(row=0, column=1, sticky="ew", padx=16)
        self._rule_status_var.trace_add("write", lambda *_: self._rule_status.configure(
            text=self._rule_status_var.get(), text_color=ui.COLOR_TEXT_SOFT))
        self._generate_button = ui.Button(actions, "Generate preview plan", self._generate_plan_from_ui, "primary")
        self._generate_button.grid(row=0, column=2)

        self._rules_list = ListPanel(
            body, [Column("", 200, 1), Column("", 130), Column("", 46, align="right")], "Saved rules",
            "Rules you've created and can reuse.",
            empty=("No saved rules yet", "Write an instruction above and save it as a reusable rule."),
            header=0, row_height=43, inset=20, margin=14)
        self._rules_list.grid(row=1, column=0, sticky="new", pady=(20, 24))
        return frame

    def _get_current_mode(self) -> OrganizationMode:
        val = self._intent_mode_var.get().lower()
        if "ai" in val:
            return OrganizationMode.AI_DIRECTED
        if "manual" in val:
            return OrganizationMode.MANUAL_DESTINATION
        return OrganizationMode.HYBRID

    def browse_manual_destination(self):
        directory = filedialog.askdirectory(title="Select Destination Folder")
        if directory:
            self._manual_dest_var.set(directory)

    def _rule_message(self, text: str, error: bool = False):
        self._rule_status_var.set(text)
        self._rule_status.configure(text_color=ui.COLOR_ERROR if error else ui.COLOR_SUCCESS)

    # -- saved rules -------------------------------------------------------------
    def _save_rule_from_ui(self):
        instr = self._instruction_var.get().strip()
        if not instr:
            self._rule_message("Write an instruction first.", error=True)
            self.instruction_entry.focus_set()
            return

        # The destination box starts out as the general sorted folder; only a folder the user
        # picked there should become part of the rule.
        chosen = self._manual_dest_var.get().strip()
        default = chosen if chosen and Path(chosen) != Path(settings.sorted_base_dir) else None
        rule, clarification = self.engine.add_instruction(instr, default_destination=default)
        if clarification or not rule:
            self._rule_message(clarification or "This instruction is not clear enough.", error=True)
            return
        self._rule_message(f"Saved rule: {rule.rule_name}")
        self._refresh_rules_list()

    def _refresh_rules_list(self):
        rows = []
        for r in self.rule_manager.get_all_rules():
            details = []
            if r.conditions.document_types:
                details.append("Type: " + ", ".join(map(words, r.conditions.document_types)))
            if r.conditions.subjects:
                details.append("Subject: " + ", ".join(r.conditions.subjects))
            if r.conditions.academic_year:
                details.append(f"Year: {r.conditions.academic_year}")
            if r.destination.root:
                details.append(f"Folder: {r.destination.root}")
            if r.destination.group_by:
                details.append("Grouped by " + " and ".join(g.lstrip("=").replace("_", " ") for g in r.destination.group_by))
            rows.append(Row(r.id, [
                Cell(r.rule_name, ", ".join(details), icon="file", tip=r.raw_instruction),
                Cell(actions=[Action(lambda rule=r: self._toggle_rule(rule.id, not rule.enabled),
                                     text="On" if r.enabled else "Off", switch=r.enabled,
                                     tip="Turn this rule off" if r.enabled else "Turn this rule on")]),
                Cell(actions=[Action(lambda rule=r: self._ask_delete_rule(rule), "trash-2", tip="Delete rule", border=False)]),
            ]))
        self._rules_list.set_rows(rows)

    def _toggle_rule(self, rule_id: str, enabled: bool):
        self.rule_manager.set_rule_enabled(rule_id, enabled)
        self._refresh_rules_list()

    def _ask_delete_rule(self, rule):
        self._confirm("Delete this rule?", f"{rule.rule_name} will no longer organize new files. "
                      "Files it has already moved stay where they are.", "Delete rule", lambda: self._delete_rule(rule.id))

    def _delete_rule(self, rule_id: str):
        self.rule_manager.delete_rule(rule_id)
        self._refresh_rules_list()

    # -- preview plan ------------------------------------------------------------
    def _generate_plan_from_ui(self):
        """Scan watched directories or prompt user for files, then build preview plan."""
        files_to_plan: list[Path] = []
        for wd in settings.watched_dirs:
            if wd.exists():
                for f in wd.iterdir():
                    if f.is_file() and f.suffix.lower() in _SUPPORTED_EXTS:
                        files_to_plan.append(f)

        if not files_to_plan:
            # Let user select files
            chosen = filedialog.askopenfilenames(
                title="Select Files to Organize",
                filetypes=[("Documents", " ".join(f"*{e}" for e in sorted(_SUPPORTED_EXTS))), ("All Files", "*.*")],
            )
            if chosen:
                files_to_plan = [Path(p) for p in chosen]

        if not files_to_plan:
            self._rule_message("No files found to organize.", error=True)
            return

        mode = self._get_current_mode()
        instr = self._instruction_var.get().strip()
        manual_dest = self._manual_dest_var.get().strip() or None
        if manual_dest and mode != OrganizationMode.MANUAL_DESTINATION and Path(manual_dest) == Path(settings.sorted_base_dir):
            manual_dest = None  # untouched default: let rules and existing folders decide

        self._rule_status_var.set(f"Reading {plural(len(files_to_plan))}…")
        self._generate_button.set(enabled=False)

        def plan_worker():
            try:
                plan = self.planner.create_plan(
                    file_paths=files_to_plan,
                    mode=mode,
                    instruction=instr,
                    manual_destination=manual_dest,
                )
                self._post(self._on_plan_created, plan)
            except Exception as exc:
                self._post(self._on_plan_failed, str(exc))

        threading.Thread(target=plan_worker, daemon=True).start()

    def _on_plan_failed(self, reason: str):
        self._generate_button.set(enabled=True)
        self._rule_message(f"The plan could not be created: {reason}", error=True)

    def _on_plan_created(self, plan):
        self._generate_button.set(enabled=True)
        self._current_plan = plan
        self._selected_item = None
        if plan.clarification:
            self._rule_message(plan.clarification, error=True)
            self._plan_message(plan.clarification, error=True)
        else:
            self._rule_message(f"Plan created for {plural(plan.total_count)}.")
            self._plan_message("")
        self.show_preview()

    def _create_rule_variables(self):
        self._intent_mode_var = ctk.StringVar(value="Hybrid")
        self._manual_dest_var = ctk.StringVar(value=str(settings.sorted_base_dir))
        self._instruction_var = ctk.StringVar(value="")
        self._rule_status_var = ctk.StringVar(value="")
