"""Settings: folders, automatic behaviour and the optional local AI."""

import threading
from pathlib import Path
from tkinter import filedialog

from app import ui_kit as ui
from app.config import settings


class SettingsScreen:
    def _create_settings_frame(self):
        frame, _ = self._page("Settings", "Configure how SortSense organizes your files.", crumb=None)
        panel = ui.panel(frame)
        panel.grid(row=2, column=0, sticky="new", pady=(0, 24))
        frame.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(0, weight=1)
        area = ui.ScrollArea(panel, ui.COLOR_PANEL)
        area.grid(row=0, column=0, sticky="nsew", padx=2, pady=(2, 0))
        body = area.inner
        body.grid_columnconfigure(0, weight=2, uniform="settings")
        body.grid_columnconfigure(1, weight=3, uniform="settings")
        self._settings_row = 0

        def option(title: str, hint: str, wide: bool = False):
            """A titled line of the page. Returns the place for its control."""
            at = self._settings_row
            self._settings_row += 2
            text = ui.row(body)
            text.grid_columnconfigure(0, weight=1)
            text.grid(row=at, column=0, columnspan=2 if wide else 1, sticky="ew", padx=(16, 90 if wide else 16), pady=12)
            ui.Text(text, title, "strong").grid(row=0, column=0, sticky="w")
            ui.Text(text, hint, "label", ui.COLOR_TEXT_SOFT).grid(row=1, column=0, sticky="ew", pady=(2, 0))
            ui.line(body).grid(row=at + 1, column=0, columnspan=2, sticky="ew", padx=(16, 12))
            holder = ui.row(body)
            holder.grid(row=at, column=1, sticky="e" if wide else "ew", padx=(0, 12), pady=10)
            holder.grid_columnconfigure(0, weight=1)
            holder.text = text
            return holder

        holder = option("Watched folders", "Folders SortSense monitors for new or changed files.")
        self._folder_holder = holder
        ui.Button(holder, "Add folder", self.browse_watch_directory, icon="folder-plus", width=116).grid(
            row=0, column=1, sticky="n", padx=(12, 0))
        self._folder_rows: list[tuple] = []
        self._show_watched_folders(self._watched_folders())

        holder = option("Sorted folder", "Destination for files after they are organized.")
        box, self.sorted_entry = ui.field(holder)
        box.grid(row=0, column=0, sticky="ew")
        self.sorted_entry.insert(0, str(settings.sorted_base_dir))
        ui.Button(holder, "Browse", self.browse_sorted_directory, icon="folder", width=116).grid(row=0, column=1, padx=(12, 0))

        def switch(title: str, hint: str, on: bool, command=None) -> ui.Switch:
            widget = ui.Switch(option(title, hint, wide=True), on, command)
            widget.grid(row=0, column=0)
            return widget

        self.auto_switch = switch("Move recognized files automatically",
                                  "Move files that match a rule or are confidently classified. When off, all files wait for review.",
                                  settings.auto_organize)
        self.ocr_switch = switch("Read scanned documents", "Extract text from scanned PDFs and images to classify them.", settings.ocr)
        self.ai_switch = switch("Use local AI", "Ask a local AI model on this device when the offline engine is unsure.",
                                settings.enable_ai, lambda _on: self._show_ai_fields())

        holder = option("Model", "The local AI model to use.")
        self._ai_status = ui.Text(holder.text, "", "label", ui.COLOR_REVIEW)
        self._model_box, self.model_entry = ui.field(holder)
        self._model_box.grid(row=0, column=0, sticky="ew")
        self.model_entry.insert(0, settings.gemma_model)
        self._model_button = ui.Button(self._model_box, "", self._open_models, "bare", "chevron-down", tip="Installed models")
        self._model_button.resize(28, 26)
        self._model_button.grid(row=0, column=2, padx=(0, 3), pady=3)
        holder = option("Host", "Address of the local AI server, for example Ollama.")
        self._host_box, self.host_entry = ui.field(holder)
        self._host_box.grid(row=0, column=0, sticky="ew")
        self.host_entry.insert(0, settings.ollama_host)

        foot = ui.row(panel)
        foot.grid(row=1, column=0, sticky="ew", padx=(18, 13), pady=(14, 16))
        foot.grid_columnconfigure(0, weight=1)
        self._settings_status = ui.Text(foot, "", "label", ui.COLOR_TEXT_SOFT)
        self._settings_status.grid(row=0, column=0, sticky="ew", padx=(0, 16))
        ui.Button(foot, "Save settings", self.save_settings, "primary", width=126).grid(row=0, column=1)
        self._show_ai_fields()
        return frame

    # -- watched folders ---------------------------------------------------------
    @staticmethod
    def _watched_folders() -> list[str]:
        return sorted(str(d) for d in settings.watched_dirs)

    @staticmethod
    def _watched_name() -> str:
        names = sorted(d.name for d in settings.watched_dirs)
        return (names[0] if names else "Downloads") + (f" +{len(names) - 1}" if len(names) > 1 else "")

    def _show_watched_folders(self, folders: list[str]):
        for box, _entry, button in self._folder_rows:
            box.destroy()
            button.destroy()
        self._folder_rows = []
        for i, folder in enumerate(folders or [""]):
            box, entry = ui.field(self._folder_holder)
            box.grid(row=i, column=0, sticky="ew", pady=(8 if i else 0, 0))
            entry.insert(0, folder)
            button = ui.Button(box, "", lambda at=i: self._remove_folder(at), "bare", "x", tip="Stop watching this folder")
            button.resize(28, 26)
            if len(folders) > 1:
                button.grid(row=0, column=2, padx=(0, 3), pady=3)
            self._folder_rows.append((box, entry, button))

    def _typed_folders(self) -> list[str]:
        return [text for _, entry, _ in self._folder_rows if (text := entry.get().strip())]

    def _remove_folder(self, at: int):
        folders = [entry.get().strip() for _, entry, _ in self._folder_rows]
        del folders[at]
        self._show_watched_folders(folders)
        self._settings_note("Click Save settings to stop watching it.")

    def browse_watch_directory(self):
        """Open native folder picker to add a watched directory."""
        directory = filedialog.askdirectory(title="Select a Folder to Watch")
        if directory:
            folders = self._typed_folders()
            path = str(Path(directory))
            if path not in folders:
                self._show_watched_folders([*folders, path])
            self._settings_note("Click Save settings to start watching it.")

    def browse_sorted_directory(self):
        directory = filedialog.askdirectory(title="Select Sorted Folder")
        if directory:
            self._set_entry(self.sorted_entry, str(Path(directory)))

    @staticmethod
    def _set_entry(entry, text: str):
        entry.delete(0, "end")
        entry.insert(0, text)

    # -- local AI ----------------------------------------------------------------
    def _show_ai_fields(self):
        """Model and host only matter while local AI is on."""
        on = self.ai_switch.get()
        ui.set_field_enabled(self._model_box, self.model_entry, on)
        ui.set_field_enabled(self._host_box, self.host_entry, on)
        self._model_button.configure(bg_color=ui.COLOR_PANEL if on else ui.COLOR_DISABLED_FILL)
        self._model_button.set(enabled=on)

    def _open_models(self):
        from app.analyzer import OllamaServiceManager

        current = self.model_entry.get().strip()
        models = list(dict.fromkeys([*([current] if current else []), settings.gemma_model, *OllamaServiceManager._available_models]))
        ui.popup_menu(self._model_box, [(m, lambda m=m: self._set_entry(self.model_entry, m)) for m in models], current)

    # -- saving ------------------------------------------------------------------
    def _settings_note(self, text: str, color=ui.COLOR_TEXT_SOFT):
        self._settings_status.configure(text=text, text_color=color)

    def save_settings(self):
        """Validate, remember for the next launch, and apply to the running engine."""
        changes = {
            "enable_ai": bool(self.ai_switch.get()),
            "auto_organize": bool(self.auto_switch.get()),
            "ocr": bool(self.ocr_switch.get()),
            "gemma_model": self.model_entry.get(),
            "ollama_host": self.host_entry.get(),
            "sorted_base_dir": self.sorted_entry.get(),
        }
        folders = self._typed_folders()
        if not folders:
            changes["watch_dirs"] = None  # back to detecting the browsers' folders
        elif folders != self._watched_folders():
            changes["watch_dirs"] = folders  # an untouched list keeps automatic detection
        # Only what differs, so an untouched value is not frozen into the settings file
        changes = {k: v for k, v in changes.items() if k == "watch_dirs" or v != self._as_shown(k)}
        old_sorted = str(settings.sorted_base_dir)
        try:
            settings.save(**changes)
        except (ValueError, OSError) as exc:
            errors = getattr(exc, "errors", None)
            reason = "; ".join(e["msg"].removeprefix("Value error, ") for e in errors()) if callable(errors) else str(exc)
            self._settings_note(f"Not saved: {reason}", ui.COLOR_ERROR)
            return
        if self._manual_dest_var.get() == old_sorted:
            self._manual_dest_var.set(str(settings.sorted_base_dir))
        self._show_watched_folders(self._watched_folders())
        self._show_watched_name()

        overridden = sorted({v for k in changes if (v := settings.env_override(k))})
        note = f" At the next launch {', '.join(overridden)} will take precedence." if overridden else ""
        self._settings_note(f"Settings saved.{note}", ui.COLOR_SUCCESS)
        self._log_raw(f"[Settings] Saved: {', '.join(changes) or 'nothing changed'}\n")
        # Off the Tk thread: waiting for the old watcher must never freeze the window
        threading.Thread(target=self._apply_settings_worker, daemon=True).start()

    @staticmethod
    def _as_shown(name: str):
        value = getattr(settings, name)
        return str(value) if isinstance(value, Path) else value

    def _apply_settings_worker(self):
        try:
            self.engine.apply_settings()
            message = f"[Settings] Watching: {'; '.join(self._watched_folders())}\n"
        except Exception as exc:
            message = f"ERROR: Could not restart watching: {exc}\n"
        self._post(self._log_raw, message)
        self._post(self.check_engine_status)
