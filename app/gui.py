"""
SortSense GUI: a thin window over SortSenseEngine (app/engine.py).

This module holds the window itself: sidebar, header, navigation and engine callbacks. The screens
are in app/screens, and the design system in app/ui_kit.py and app/ui_table.py. The engine works on
its own threads; whatever they have to say is queued with _post() and handled on the Tk thread.
"""

import queue
import sys
import threading
from datetime import date, datetime
from pathlib import Path

import customtkinter as ctk

from app import ui_kit as ui
from app.config import settings
from app.engine import SortSenseEngine
from app.events import FileEvent
from app.intent import OrganizationPlan
from app.proposals import APPROVED, EXECUTED, EXECUTING, FAILED, PENDING
from app.screens.activity import ActivityScreen, Event
from app.screens.common import local_time as _local_time  # noqa: F401  (used by the tests)
from app.screens.common import looks_like as _looks_like  # noqa: F401
from app.screens.common import plural, why_review, words
from app.screens.dialogs import Dialogs
from app.screens.history import HistoryScreen
from app.screens.overview import OverviewScreen
from app.screens.preview import PreviewScreen
from app.screens.review import ReviewScreen
from app.screens.rules import RulesScreen
from app.screens.settings import SettingsScreen

ctk.set_default_color_theme("blue")

_THEMES = {"light": ("Light mode", "sun"), "dark": ("Dark mode", "moon"), "system": ("System theme", "monitor")}


class SortSenseApp(OverviewScreen, ReviewScreen, RulesScreen, PreviewScreen, HistoryScreen, ActivityScreen,
                   SettingsScreen, Dialogs, ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode(settings.theme)
        super().__init__()
        ui.install(self)
        self.title("SortSense")
        self._fit_screen()
        self.configure(fg_color=ui.COLOR_BG)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # State behind the screens
        self._events: list[Event] = []  # newest first
        self._event_number = 0
        self._arrivals: dict[Path, datetime] = {}
        self._ignored_today: set[Path] = set()   # detected today, and rejected or skipped
        self._ignored_day = date.today()
        self._undoing: set[str] = set()
        self._name_entries: dict = {}
        self._pages_to_refresh: set[str] = set()
        self._current_page = ""
        self._current_plan: OrganizationPlan | None = None
        self._watch_error = ""
        self._dialog = self._toast_box = self._toast_job = None
        self._review_buttons: list[ui.Button] = []
        self._folder_labels: list[ui.Text] = []
        self._inbox: queue.SimpleQueue = queue.SimpleQueue()
        self._is_shutting_down = False

        self.engine = SortSenseEngine()
        self.rule_manager = self.engine.rules
        self.history_manager = self.engine.history
        self.planner = self.engine.planner
        self.executor = self.engine.executor
        self.proposals = self.engine.proposals
        self.academic_config = self.engine.academic_config

        self._create_rule_variables()
        self._search_var = ctk.StringVar(value="")
        self._compact = False   # sidebar folded by the user
        self._inset = 20
        self._create_sidebar()
        self._create_header()
        self.main = ui.row(self)
        self.main.grid(row=1, column=1, sticky="nsew", padx=self._inset)
        self.main.grid_rowconfigure(0, weight=1)
        self.main.grid_columnconfigure(0, weight=1)
        self.frames: dict[str, ctk.CTkFrame] = {}
        for name, create in (
            ("Overview", self._create_overview_frame), ("Review queue", self._create_review_frame),
            ("Rules", self._create_rules_frame), ("Preview plan", self._create_preview_frame),
            ("History & undo", self._create_history_frame), ("Activity log", self._create_activity_frame),
            ("Settings", self._create_settings_frame),
        ):
            self.frames[name] = create()
        self._refreshers = {
            "Overview": self._refresh_overview, "Review queue": self._refresh_review_queue, "Rules": self._refresh_rules_list,
            "Preview plan": self._refresh_preview_list, "History & undo": self._refresh_history_list,
            "Activity log": self._refresh_event_log,
        }

        self.protocol("WM_DELETE_WINDOW", self._on_closing)
        self.bind("<Configure>", self._on_resize, add="+")
        self.bind("<Control-f>", lambda _e: self._focus_search())
        self._set_app_icon()
        self._show_watched_name()
        self.start_background_watcher()
        self._update_counters()
        self.show_overview()
        self._drain()
        self.check_engine_status()
        self.after(500, self._check_first_run)

    # -------------------------------------------------------------------
    # Window
    # -------------------------------------------------------------------

    def _fit_screen(self):
        """1080 x 756, at least 960 x 640, but never larger than the screen at its scaling."""
        scale = self._get_window_scaling()
        width, height = self.winfo_screenwidth() / scale, (self.winfo_screenheight() - 80) / scale
        self.geometry(f"{int(min(1080, width))}x{int(min(756, height))}")
        self.minsize(int(min(960, width)), int(min(640, height)))

    def _set_app_icon(self):
        """Set window icon from bundled assets if available."""
        try:
            from app.resources import get_resource_path
            ico_path = get_resource_path("assets/icon.ico")
            if ico_path.exists():
                self.iconbitmap(str(ico_path))
        except Exception:
            pass

    def _on_closing(self):
        """Clean shutdown protocol when application window is closed."""
        self._is_shutting_down = True
        try:
            self.engine.stop(timeout=1.0)
            for job in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", job)  # nothing may run on a closed window
        except Exception:
            pass
        self.destroy()

    def _on_resize(self, event):
        if event.widget is self:
            self._lay_out_window(event.width / self._get_window_scaling())

    def _lay_out_window(self, width: float):
        narrow = width < 1040
        inset = 16 if narrow else 20
        side = 56 if self._compact else 168 if narrow else 190
        if side != self._sidebar.cget("width"):
            self._sidebar.configure(width=side)
        if inset != self._inset:
            self._inset = inset
            self.main.grid_configure(padx=inset)
            self._crumb_bar.grid_configure(padx=(inset - 6, 8))

    def inset_px(self) -> int:
        """Space left of the pages, in real pixels."""
        return round(self._inset * self._get_window_scaling())

    # -- work from other threads -------------------------------------------------
    def _post(self, handler, *args):
        """Run *handler* on the Tk thread. Safe to call from any thread."""
        self._inbox.put((handler, args))

    def _drain(self):
        if self._is_shutting_down:
            return
        for _ in range(200):
            try:
                handler, args = self._inbox.get_nowait()
            except queue.Empty:
                break
            try:
                handler(*args)
            except Exception:
                self.report_callback_exception(*sys.exc_info())
        self.after(60, self._drain)

    # -------------------------------------------------------------------
    # Sidebar, header and navigation
    # -------------------------------------------------------------------

    def _create_sidebar(self):
        self._sidebar = bar = ctk.CTkFrame(self, width=190, corner_radius=0, fg_color=ui.COLOR_BG)
        bar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(0, weight=1)
        bar.grid_rowconfigure(2, weight=1)
        ui.line(bar, vertical=True).grid(row=0, column=1, rowspan=4, sticky="ns")

        brand = ctk.CTkFrame(bar, fg_color="transparent", corner_radius=0, height=48, width=0)
        brand.grid(row=0, column=0, sticky="ew")
        brand.grid_propagate(False)
        brand.grid_rowconfigure(0, weight=1)
        brand.grid_columnconfigure(1, weight=1)
        self._logo = ui.Logo(brand, 22)
        self._logo.grid(row=0, column=0, padx=(20, 10))
        self._wordmark = ui.Text(brand, "SortSense", "wordmark")
        self._wordmark.grid(row=0, column=1, sticky="w")
        self._fold_button = ui.Button(brand, "", self._fold_sidebar, "bare", "panel-left", tip="Fold the sidebar")
        self._fold_button.grid(row=0, column=2, padx=(0, 6))
        ui.line(brand).grid(row=1, column=0, columnspan=3, sticky="ew")

        nav = ui.row(bar)
        nav.grid(row=1, column=0, sticky="ew", padx=(12, 8), pady=(12, 0))
        nav.grid_columnconfigure(0, weight=1)
        self._nav: dict[str, ui.NavItem] = {}
        self._sections: list[tuple] = []
        at = 0
        for section, items in (
            ("", (("Overview", "layout-grid", self.show_overview),)),
            ("Workspace", (("Review queue", "folder", self.show_review), ("Rules", "layers", self.show_rules),
                           ("Preview plan", "plan", self.show_preview))),
            ("Activity", (("History & undo", "history", self.show_history), ("Activity log", "trend", self.show_activity))),
        ):
            group = ui.row(nav)
            group.grid_columnconfigure(0, weight=1)
            if section:
                toggle = ui.SectionToggle(nav, section, lambda on, g=group: g.grid() if on else g.grid_remove())
                toggle.grid(row=at, column=0, sticky="ew", pady=(10, 2))
                self._sections.append((toggle, group))
            group.grid(row=at + 1, column=0, sticky="ew")
            at += 2
            for i, (name, icon, command) in enumerate(items):
                self._nav[name] = ui.NavItem(group, name, icon, command)
                self._nav[name].grid(row=i, column=0, sticky="ew", pady=(0, 4))

        bottom = ui.row(bar)
        bottom.grid(row=3, column=0, sticky="ew", pady=(0, 14))
        bottom.grid_columnconfigure(0, weight=1)
        ui.line(bottom).grid(row=0, column=0, sticky="ew", padx=(12, 0), pady=(0, 4))
        self._nav["Settings"] = ui.NavItem(bottom, "Settings", "settings", self.show_settings)
        text, icon = _THEMES[settings.theme]
        self._theme_item = ui.NavItem(bottom, text, icon, self._open_theme_menu)
        self._status_item = ui.NavItem(bottom, "Starting", None, self._open_status, dot=ui.COLOR_DISABLED)
        for i, item in enumerate((self._nav["Settings"], self._theme_item, self._status_item), start=1):
            item.grid(row=i, column=0, sticky="ew", padx=(12, 8), pady=(0, 2))

    def _fold_sidebar(self):
        self._compact = compact = not self._compact
        for item in (*self._nav.values(), self._theme_item, self._status_item):
            item.set(compact=compact)
        for toggle, group in self._sections:
            if compact:
                toggle.grid_remove()
                group.grid()
            else:
                toggle.grid()
                if not toggle.open:
                    group.grid_remove()
        if compact:
            self._logo.grid_remove()
            self._wordmark.grid_remove()
            self._fold_button.grid_configure(column=0, columnspan=3, padx=12)
        else:
            self._logo.grid()
            self._wordmark.grid()
            self._fold_button.grid_configure(column=2, columnspan=1, padx=(0, 6))
        self._fold_button.set(tip="Unfold the sidebar" if compact else "Fold the sidebar")
        self._lay_out_window(self.winfo_width() / self._get_window_scaling())

    def _create_header(self):
        bar = ctk.CTkFrame(self, corner_radius=0, fg_color=ui.COLOR_BG, height=48, width=0)
        bar.grid(row=0, column=1, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_rowconfigure(0, weight=1)
        bar.grid_columnconfigure(1, weight=1)
        self._crumb_bar = ui.row(bar)
        self._crumb_bar.grid(row=0, column=0, padx=(14, 8))
        self._crumb_home = ui.Button(self._crumb_bar, "Workspace", self.show_overview, "ghost")
        self._crumb_folder = ui.Button(self._crumb_bar, "", self.show_overview, "ghost")
        self._crumb = ui.Text(self._crumb_bar, "", "strong")
        for widget in (self._crumb_home, ui.Text(self._crumb_bar, "/", color=ui.COLOR_TEXT_SOFT),
                       self._crumb_folder, ui.Text(self._crumb_bar, "/", color=ui.COLOR_TEXT_SOFT)):
            widget.pack(side="left")
        self._crumb.pack(side="left", padx=(8, 0))

        box, self._search_entry = ui.field(bar, "search", placeholder_text="Search files")
        box.configure(width=198)
        box.grid(row=0, column=2, padx=(8, 8))
        box.grid_propagate(False)
        box.grid_rowconfigure(0, weight=1)
        self._search_hint = ui.Text(box, "Ctrl+F", "hint", ui.COLOR_TEXT_MUTED)
        self._search_hint.grid(row=0, column=2, padx=(0, 10))
        self._search_clear = ui.Button(box, "", self._clear_search, "bare", "x", tip="Clear the search")
        self._search_clear.resize(26, 26)
        self._search_entry.bind("<KeyRelease>", lambda _e: self._on_search())
        self._search_entry.bind("<Escape>", lambda _e: self._clear_search())
        self._search_job = None
        ui.Button(bar, "", self._show_help, "bare", "circle-help", tip="Help").grid(row=0, column=3, padx=(0, 14))
        ui.line(bar).grid(row=1, column=0, columnspan=4, sticky="ew")

    def _page(self, title: str, subtitle: str, crumb: str | None = "") -> tuple:
        """
        Empty screen with its heading, and the place for its buttons. Content starts at row 2.
        *crumb* is the icon of a line with the name of the screen, "" for the watched folder, None for no line.
        """
        frame = ui.row(self.main)
        frame.grid_columnconfigure(0, weight=1)
        if crumb is not None:
            holder = ui.row(frame)
            holder.grid(row=0, column=0, sticky="w", pady=(10, 0))
            ui.Icon(holder, crumb or "folder", size=18).pack(side="left", padx=(1, 8))
            name = ui.Text(holder, title)
            name.pack(side="left")
            if not crumb:
                self._folder_labels.append(name)
                ui.Text(holder, "•", "hint", ui.COLOR_TEXT_MUTED).pack(side="left", padx=9)
                ui.Text(holder, "Local folder", "label", ui.COLOR_TEXT_SOFT).pack(side="left")
        heading = ui.row(frame)
        heading.grid(row=1, column=0, sticky="ew", pady=(13 if crumb is not None else 16, 19))
        heading.grid_columnconfigure(0, weight=1)
        ui.Text(heading, title, "title").grid(row=0, column=0, sticky="ew")
        ui.Text(heading, subtitle, color=ui.COLOR_TEXT_SOFT).grid(row=1, column=0, sticky="ew")
        actions = ui.row(heading)
        actions.grid(row=0, column=1, rowspan=2, padx=(16, 0))
        return frame, actions

    def _review_button(self, parent) -> ui.Button:
        """'Review 2 files', kept up to date by _update_counters."""
        button = ui.Button(parent, "", self.show_review, "primary")
        self._review_buttons.append(button)
        return button

    def _show(self, name: str):
        if name == "Settings" and self._search_text():
            self._clear_search()
        previous = self.frames.get(self._current_page)
        self._current_page = name
        if name in self._refreshers:
            self._refreshers[name]()
        if previous is not None and previous is not self.frames[name]:
            previous.grid_forget()
        for other, item in self._nav.items():
            item.set(selected=other == name)
        self._crumb.configure(text=name)
        self.frames[name].grid(row=0, column=0, sticky="nsew")

    def show_overview(self):
        self._show("Overview")

    def show_review(self):
        self._show("Review queue")
        self.after(10, lambda: self._current_page == "Review queue" and self._queue.table.focus_set())

    def show_rules(self):
        self._show("Rules")

    def show_preview(self):
        self._show("Preview plan")

    def show_history(self):
        self._show("History & undo")

    def show_activity(self):
        self._show("Activity log")

    def show_settings(self):
        self._show("Settings")

    def _refresh_page(self):
        """Draw the open screen again."""
        if self._current_page in self._refreshers:
            self._refreshers[self._current_page]()

    def _touch(self, *pages: str):
        """Something on these pages changed. Refreshes once for a burst, and only the page that is open."""
        if self._current_page not in pages or self._current_page in self._pages_to_refresh:
            return  # opening a page draws it anyway
        page = self._current_page

        def run_once():
            self._pages_to_refresh.discard(page)
            if page == self._current_page:
                self._refreshers[page]()

        self._pages_to_refresh.add(page)
        self.after(80, run_once)

    # -- search --------------------------------------------------------------------
    def _search_text(self) -> str:
        return self._search_var.get()

    def _matches(self, *names: str) -> bool:
        wanted = self._search_var.get()
        return not wanted or any(wanted in name.lower() for name in names)

    def _focus_search(self):
        self._search_entry.focus_set()
        self._search_entry.select_range(0, "end")
        return "break"

    def _clear_search(self):
        self._search_entry.delete(0, "end")
        self._on_search(now=True)

    def _on_search(self, now: bool = False):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(1 if now else 150, self._search)

    def _search(self):
        self._search_job = None
        text = self._search_entry.get().strip().lower()
        if text == self._search_var.get():
            return
        self._search_var.set(text)
        if text:
            self._search_hint.grid_forget()
            self._search_clear.grid(row=0, column=2, padx=(0, 4))
        else:
            self._search_clear.grid_forget()
            self._search_hint.grid(row=0, column=2, padx=(0, 10))
        if text and self._current_page in ("Rules", "Settings"):
            self._show("Overview")  # these two list no files
        else:
            self._refresh_page()

    # -- theme ---------------------------------------------------------------------
    def _open_theme_menu(self):
        ui.popup_menu(self._theme_item, [(text, lambda v=value: self.change_theme(v)) for value, (text, _) in _THEMES.items()],
                      _THEMES[settings.theme][0])

    def change_theme(self, theme: str):
        """Apply to the whole window now, and remember for the next launch."""
        ctk.set_appearance_mode(theme)
        text, icon = _THEMES[theme]
        self._theme_item.set(text=text, icon=icon)
        try:
            settings.save(theme=theme)
        except OSError as exc:
            settings.theme = theme
            self._toast(f"The theme could not be saved: {exc}", error=True)

    # -- short messages ------------------------------------------------------------
    def _toast(self, text: str, error: bool = False):
        """Answer to a click, shown at the bottom of the screen for a few seconds."""
        self._hide_toast()
        self._toast_box = box = ui.panel(self.main)
        limit = max(240, self.main.winfo_width() / self._get_window_scaling() - 120)
        message = ui.Text(box, text, color=ui.COLOR_ERROR if error else ui.COLOR_TEXT, icon="triangle-alert" if error else "check")
        if message.cget("width") > limit:
            message.resize(width=limit)
        message.pack(padx=14, pady=10)
        box.place(relx=0.5, rely=1, y=-20, anchor="s")
        box.lift()
        self._toast_job = self.after(8000 if error else 4000, self._hide_toast)

    def _hide_toast(self):
        if self._toast_job:
            self.after_cancel(self._toast_job)
        if self._toast_box is not None:
            self._toast_box.destroy()
        self._toast_box = self._toast_job = None

    # -------------------------------------------------------------------
    # Watcher and engine
    # -------------------------------------------------------------------

    def start_background_watcher(self):
        """Start the engine. Its callbacks arrive on worker threads and are handed to the Tk thread."""
        self.engine.on_event = lambda event: self._post(self._on_file_detected, event)
        self.engine.on_result = lambda proposal: self._post(self._on_proposal, proposal)
        self.engine.on_skipped = lambda path, reason: self._post(self._on_file_skipped, path, reason)
        try:
            self.engine.start()
        except Exception as exc:
            self._watch_error = str(exc)
            self._log_raw(f"ERROR: Watching could not start: {exc}\n")

    def check_engine_status(self):
        """Look at the folders and the optional AI every ten seconds, without holding up the window."""
        if getattr(self, "_status_job", None):
            self.after_cancel(self._status_job)
        self._status_job = self.after(10000, self.check_engine_status)

        def check():
            missing = [d for d in sorted(settings.watched_dirs) if not d.is_dir()]
            try:
                from app.analyzer import OllamaServiceManager
                key, _ = OllamaServiceManager.engine_state()
            except Exception:
                key = "deterministic"
            self._post(self._show_engine_status, key, missing)

        threading.Thread(target=check, daemon=True).start()

    def _show_engine_status(self, key: str, missing: list[Path]):
        if missing:
            text, dot = f"{missing[0].name} not found", ui.COLOR_ERROR
        elif not self.engine.running:
            text, dot = "Watching failed" if self._watch_error else "Offline engine paused", ui.COLOR_ERROR
        else:
            text, dot = f"Watching {self._watched_name()}", ui.COLOR_SUCCESS_DOT
        self._status_item.set(text=text, dot=dot)
        ai = {"deterministic": "", "gemma_active": "Ready",
              "model_missing": f"Not installed. Run: ollama pull {settings.gemma_model}",
              "ollama_unavailable": "The AI server cannot be reached. The offline engine is used.",
              "request_failed": "The last request failed. The offline engine is used."}.get(key, "")
        self._ai_status.configure(text=ai, text_color=ui.COLOR_SUCCESS if key == "gemma_active" else ui.COLOR_REVIEW)
        if ai:
            self._ai_status.grid(row=2, column=0, sticky="ew", pady=(2, 0))
        else:
            self._ai_status.grid_forget()
        if self._current_page == "Activity log":
            self._show_live()

    def _open_status(self):
        """The folder status leads to where it can be dealt with."""
        if self._status_item.text.startswith("Watching ") and not self._watch_error:
            self.show_activity()
        else:
            self.show_settings()

    def _show_watched_name(self):
        name = self._watched_name()
        self._crumb_folder.set(text=name)
        for label in self._folder_labels:
            label.configure(text=name)
        self._status_item.set(text=f"Watching {name}")

    def _on_file_detected(self, event: FileEvent):
        when = event.timestamp.astimezone()
        self._arrivals[event.path] = when
        self._add_event("Detected", "success", event.file_name, f"{words(event.event_type)} in {event.path.parent.name}", when)

    def _on_file_skipped(self, path: Path, reason: str):
        self._ignored(path)
        self._add_event("Skipped", "neutral", path.name, reason[:1].upper() + reason[1:])

    def _on_proposal(self, proposal):
        """Show what the engine did with a file."""
        if proposal.status == EXECUTED:
            self._log_move(proposal.original_name, proposal.executed_path)
        elif proposal.status == FAILED:
            self._add_event("Failed", "error", proposal.original_name, str(proposal.error))
        else:
            self._add_event("Needs review", "review", proposal.original_name, why_review(proposal)[0])
        self._update_counters()
        self._touch("Overview", "Review queue", "History & undo")

    def _arrived(self, proposal) -> datetime:
        """When a waiting file came in: when it was seen, or else what the file itself says."""
        known = self._arrivals.get(proposal.source_path)
        if known is None:
            try:
                stat = proposal.source_path.stat()
                known = datetime.fromtimestamp(max(stat.st_mtime, stat.st_ctime)).astimezone()
            except (OSError, OverflowError, ValueError):
                known = datetime.now().astimezone()
            self._arrivals[proposal.source_path] = known
        return known

    def _ignored(self, path: Path):
        """Count a file that arrived today but was not organized."""
        if self._ignored_day != date.today():
            self._ignored_day = date.today()
            self._ignored_today.clear()
        when = self._arrivals.get(path)
        if when is not None and when.date() == self._ignored_day:
            self._ignored_today.add(path)

    def _update_counters(self):
        """Files waiting for approval or execution, in the sidebar and on the Review buttons."""
        counts = self.proposals.counts()
        waiting = counts[PENDING] + counts[APPROVED] + counts[EXECUTING] + counts[FAILED]
        self._nav["Review queue"].set(count=waiting)
        for button in self._review_buttons:
            button.set(text=f"Review {plural(waiting)}" if waiting else "Nothing to review", enabled=bool(waiting),
                       icon_after="arrow-up-right" if waiting else None)


def run() -> None:
    """Open the app, unless it is already open."""
    from app.instance import acquire
    from app.logs import setup_logging

    setup_logging()
    if not acquire():
        from tkinter import Tk, messagebox
        root = Tk()
        root.withdraw()
        messagebox.showinfo("SortSense", "SortSense is already running.")
        root.destroy()
        return
    SortSenseApp().mainloop()


if __name__ == "__main__":
    run()
