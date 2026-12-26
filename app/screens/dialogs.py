"""Welcome, help and confirmation dialogs."""

from app import __version__
from app import ui_kit as ui
from app.config import settings_file
from app.screens.common import Dialog


class Dialogs:
    def _check_first_run(self):
        """Show the introduction on the first launch."""
        marker_file = settings_file().parent / ".first_run_completed"
        if not marker_file.exists():
            self._show_welcome_dialog(marker_file)

    def _show_welcome_dialog(self, marker_file=None):
        """Introduction, shown over the Overview."""
        self.show_overview()
        dialog = Dialog(self, 420, on_close=self._files.table.focus_set)
        body = dialog.body
        ui.Logo(body, 38).grid(row=0, column=0)
        ui.Text(body, "Welcome to SortSense", "title").grid(row=1, column=0, pady=(12, 14))
        points = ui.row(body)
        points.grid(row=2, column=0, sticky="ew", padx=16)
        points.grid_columnconfigure(1, weight=1)
        for i, (icon, text) in enumerate((("folder", f"Watch your {self._watched_name()} folder."),
                                          ("layers", "Rename and sort files locally."),
                                          ("rotate-ccw", "Review uncertain files and undo moves."))):
            ui.Icon(points, icon, size=18).grid(row=i, column=0, padx=(0, 20), pady=7)
            ui.Text(points, text).grid(row=i, column=1, sticky="ew", pady=7)
        ui.line(body).grid(row=3, column=0, sticky="ew", pady=(12, 16))
        example = ui.row(body)
        example.grid(row=4, column=0)
        ui.Icon(example, "file", size=18).pack(side="left", padx=(0, 10))
        ui.Text(example, "DOC-WA0012.pdf").pack(side="left")
        ui.Icon(example, "arrow-right").pack(side="left", padx=8)
        ui.Text(example, "Electricity_Bill_Sep_2026.pdf").pack(side="left")

        def on_get_started():
            if marker_file is not None:
                try:
                    marker_file.parent.mkdir(parents=True, exist_ok=True)
                    marker_file.write_text("SortSense first run completed", encoding="utf-8")
                except OSError:
                    pass  # the introduction will simply be shown again
            dialog.close()

        dialog.first = ui.Button(body, "Get started", on_get_started, "primary", width=206)
        dialog.first.grid(row=5, column=0, pady=(24, 4))
        self._dialog = dialog
        return dialog

    def _show_help(self):
        dialog = Dialog(self, 420)
        body = dialog.body
        ui.Text(body, "Help", "title").grid(row=0, column=0, sticky="w", pady=(0, 10))
        keys = ui.row(body)
        keys.grid(row=1, column=0, sticky="ew")
        keys.grid_columnconfigure(1, weight=1)
        for i, (key, text) in enumerate((("Ctrl+F", "Search files"), ("Tab", "Move between controls"),
                                         ("Up, Down", "Move through a list"), ("Left, Right", "Move between the actions of a row"),
                                         ("Enter", "Open or activate"), ("Esc", "Clear the search or close a dialog"))):
            ui.Text(keys, key, "strong").grid(row=i, column=0, sticky="w", padx=(0, 24), pady=5)
            ui.Text(keys, text).grid(row=i, column=1, sticky="ew", pady=5)
        ui.Text(body, f"SortSense {__version__}. Your data is kept in {settings_file().parent}", "label",
                ui.COLOR_TEXT_SOFT).grid(row=2, column=0, sticky="ew", pady=(12, 20))
        foot = ui.row(body)
        foot.grid(row=3, column=0, sticky="e")
        ui.Button(foot, "Show introduction", lambda: (dialog.close(), self._show_welcome_dialog())).pack(side="left", padx=(0, 12))
        dialog.first = ui.Button(foot, "Close", dialog.close, "primary", width=92)
        dialog.first.pack(side="left")
        self._dialog = dialog
        return dialog

    def _confirm(self, title: str, text: str, action: str, command):
        dialog = Dialog(self, 420)
        body = dialog.body
        ui.Text(body, title, "title").grid(row=0, column=0, sticky="w", pady=(0, 8))
        ui.Text(body, text, color=ui.COLOR_TEXT_SOFT).grid(row=1, column=0, sticky="ew", pady=(0, 24))
        foot = ui.row(body)
        foot.grid(row=2, column=0, sticky="e")
        dialog.first = ui.Button(foot, "Cancel", dialog.close, width=92)
        dialog.first.pack(side="left", padx=(0, 12))
        dialog.confirm = ui.Button(foot, action, lambda: (dialog.close(), command()), "primary")
        dialog.confirm.pack(side="left")
        self._dialog = dialog
        return dialog
