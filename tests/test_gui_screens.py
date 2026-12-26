"""The real window with its eight screens. Files, settings and history live in temporary folders."""
import json
import os
import re
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path

import customtkinter as ctk
import pytest

from app import ui_kit as ui
from app.config import Settings, settings
from app.intent import OrganizationMode, OrganizationPlan, OrganizationPlanItem, PlanItemStatus
from app.proposals import APPROVED, PENDING, Proposal
from app.resources import get_resource_path
from app.ui_table import Cell, Column, Row, Table

SCREENS = {
    "Overview": "show_overview", "Review queue": "show_review", "Rules": "show_rules", "Preview plan": "show_preview",
    "History & undo": "show_history", "Activity log": "show_activity", "Settings": "show_settings",
}


def wait(app, until=lambda: False, seconds: float = 0.15) -> bool:
    """Run the window until *until* is true. False when the time is up."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        if until():
            return True
        time.sleep(0.005)
    return until()


@pytest.fixture
def app(tmp_path, monkeypatch):
    try:
        probe = tk.Tk()
        probe.destroy()
    except tk.TclError as exc:
        pytest.skip(f"No display: {exc}")
    from app.gui import SortSenseApp

    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    monkeypatch.setenv("SORTSENSE_WATCHED_DIR", str(downloads))
    monkeypatch.setattr(settings, "sorted_base_dir", tmp_path / "Sorted")
    monkeypatch.setattr(SortSenseApp, "start_background_watcher", lambda self: None)  # test_watcher covers it
    settings_file = Path(os.environ["SORTSENSE_SETTINGS_FILE"])
    (settings_file.parent / ".first_run_completed").write_text("done")
    window = SortSenseApp()
    window.errors = []
    window.report_callback_exception = lambda kind, value, trace: window.errors.append(value)
    window.downloads, window.target = downloads, tmp_path / "Documents"
    window.target.mkdir()
    wait(window)
    yield window
    errors = window.errors
    window._on_closing()
    ctk.set_appearance_mode("light")
    assert errors == []


def waiting(app, name="scan.txt", folder=True, confidence=0.5, **kw) -> Proposal:
    """A file in Downloads that waits for review."""
    path = app.downloads / name
    path.write_text("content")
    p = Proposal(source_path=path, original_name=name, proposed_name=kw.pop("proposed", name), category="other",
                 destination_dir=app.target if folder else None, confidence=confidence, **kw)
    app.proposals.add(p)
    app._update_counters()
    return p


def moved(app, name="DOC-1.pdf", new="Bill.pdf", confidence=0.96):
    """A finished move, with its file."""
    path = app.downloads / name
    path.write_text("content")
    return app.executor.execute_move(path, app.target, new, confidence=confidence)


def texts(widget) -> str:
    """Everything a table or a label shows."""
    if isinstance(widget, Table):
        return "\n".join(f"{c.text} {c.sub}" for r in widget.rows for c in r.cells)
    return widget._text


def plan_for(app, *names) -> OrganizationPlan:
    items = []
    for name in names:
        (app.downloads / name).write_text(name)
        items.append(OrganizationPlanItem(
            original_path=app.downloads / name, original_filename=name, detected_document_type="invoice",
            proposed_destination=app.target, proposed_filename=f"New_{name}", confidence=0.72, explanation=""))
    app._current_plan = OrganizationPlan(mode=OrganizationMode.HYBRID, items=items)
    app.show_preview()
    return app._current_plan


# -- navigation and empty states ---------------------------------------------------

def test_every_screen_opens_and_is_marked_in_the_sidebar(app):
    for name, show in SCREENS.items():
        getattr(app, show)()
        app.update()
        assert [n for n, f in app.frames.items() if f.winfo_ismapped()] == [name]
        assert [n for n, item in app._nav.items() if item._selected] == [name]
        assert texts(app._crumb) == name


def test_sidebar_items_can_be_used_with_the_keyboard(app):
    app._nav["Rules"].canvas.focus_force()
    app.update()
    app._nav["Rules"].canvas.event_generate("<Return>")
    app.update()
    assert app._current_page == "Rules"
    assert int(app._nav["Rules"].canvas.cget("takefocus")) == 1


def test_a_new_installation_shows_no_invented_data(app):
    assert app._stats.values() == ["0", "0", "0", "0"]
    for show in SCREENS.values():
        getattr(app, show)()
        app.update()
    assert app._files.table.rows == app._queue.table.rows == app._plan_list.table.rows == []
    assert "No files yet" in texts(app._files._empty_title)
    assert "Nothing to review" in texts(app._queue._empty_title)
    assert "Nothing to preview" in texts(app._plan_list._empty_title)
    assert "No saved rules yet" in texts(app._rules_list._empty_title)
    assert "No files moved yet" in texts(app._history_panels[0].title)
    for button in (*app._review_buttons, app._review_execute, app._approve_all_button, app._plan_execute, app._plan_cancel,
                   app._detail_action, *app._plan_tools):
        assert not button._enabled


def test_sidebar_folds_and_unfolds(app):
    app._fold_sidebar()
    wait(app)
    assert app._sidebar.cget("width") == 56 and not app._wordmark.winfo_ismapped()
    app._fold_sidebar()
    wait(app)
    assert app._sidebar.cget("width") > 150 and app._wordmark.winfo_ismapped()


# -- theme -------------------------------------------------------------------------

def test_theme_applies_at_once_and_is_remembered(app):
    for theme, index in (("dark", 1), ("light", 0)):
        app.change_theme(theme)
        app.update()
        assert app._stats.canvas.cget("bg") == ui.COLOR_BG[index]
        assert app._files.table.canvas.cget("bg") == ui.COLOR_PANEL[index]
        assert app._overview_area._area.cget("bg") == ui.COLOR_BG[index]
        assert json.loads(Path(os.environ["SORTSENSE_SETTINGS_FILE"]).read_text())["theme"] == theme
        assert Settings.load().theme == theme


def test_an_unknown_theme_falls_back_to_light(monkeypatch):
    monkeypatch.setenv("SORTSENSE_THEME", "purple")
    assert Settings.load().theme == "light"


# -- overview ----------------------------------------------------------------------

def test_overview_counts_and_lists_real_files(app):
    moved(app)
    waiting(app)
    app.show_overview()
    assert app._stats.values() == ["2", "1", "1", "0"]
    shown = texts(app._files.table)
    assert "Bill.pdf From: DOC-1.pdf" in shown and "scan.txt" in shown
    assert "scan.txt" in texts(app._waiting.table)


def test_overview_opens_where_early_dates_cannot_be_converted(app, monkeypatch):
    """Windows raises OSError for local dates around 1970."""
    class WindowsDatetime(datetime):
        @classmethod
        def fromtimestamp(cls, stamp, tz=None):
            if stamp < 86400:
                raise OSError(22, "Invalid argument")
            return super().fromtimestamp(stamp, tz)

        def astimezone(self, tz=None):
            if self.year <= 1970:
                raise OSError(22, "Invalid argument")
            return super().astimezone(tz)

    for module in ("app.gui", "app.screens.overview", "app.screens.common"):
        monkeypatch.setattr(f"{module}.datetime", WindowsDatetime)
    dated = moved(app)
    undated = moved(app, "DOC-2.pdf", "Old.pdf").model_copy(update={"timestamp": "1969-05-01T00:00:00+00:00"})
    monkeypatch.setattr(app.history_manager, "get_history", lambda: [undated, dated])
    for show in SCREENS.values():
        getattr(app, show)()
        app.update()
    app.show_overview()
    assert [r.cells[0].text for r in app._files.table.rows] == ["Bill.pdf", "Old.pdf"]


def test_selecting_a_file_shows_its_details(app):
    record = moved(app)
    p = waiting(app)
    app.show_overview()
    app._select_file(f"r{record.operation_id}")
    values = {name: texts(widget) for name, (_, widget) in app._detail_values.items()}
    assert values["Original name"] == "DOC-1.pdf" and values["New name"] == "Bill.pdf" and values["Confidence"] == "96%"
    assert app._detail_action._text == "Undo move"
    app._select_file(f"p{p.id}")
    assert app._detail_action._text == "Open in review queue"
    app._detail_action.invoke()
    assert app._current_page == "Review queue" and app._selected_review == p.id


def test_tabs_and_file_types_filter_the_list(app):
    moved(app)
    waiting(app)
    app.show_overview()
    rows = lambda: [r.cells[0].text for r in app._files.table.rows]  # noqa: E731
    app._tabs.choose("Organized")
    assert rows() == ["Bill.pdf"]
    app._tabs.choose("Needs review")
    assert rows() == ["scan.txt"]
    app._tabs.choose("All files")
    app._type_filter.choose("PDF files")
    assert rows() == ["Bill.pdf"]


def test_search_filters_every_list_and_can_be_cleared(app):
    moved(app)
    waiting(app)
    app.show_rules()
    app._search_entry.insert(0, "BILL")
    app._on_search(now=True)
    assert wait(app, lambda: app._current_page == "Overview", 2)  # Rules lists no files
    assert [r.cells[0].text for r in app._files.table.rows] == ["Bill.pdf"]
    app.show_review()
    assert app._queue.table.rows == [] and "No matching files" in texts(app._queue._empty_title)
    app.show_history()
    assert "Bill.pdf" in texts(app._history_panels[0].table)
    app._clear_search()
    app.show_review()
    assert wait(app, lambda: len(app._queue.table.rows) == 1, 2)


def test_content_stays_visible_when_a_hidden_screen_gets_shorter(app):
    """A scroll area that asks for one pixel of width is never laid out again by Tk."""
    for i in range(12):
        moved(app, f"DOC-{i}.pdf", f"Bill_{i}.pdf")
    app.show_overview()
    wait(app)
    app.show_rules()
    wait(app)
    app._search_entry.insert(0, "Bill_3")
    app._on_search(now=True)
    wait(app, seconds=0.5)
    assert app._current_page == "Overview"
    assert app._overview_area._area.winfo_ismapped() and app._files.table.winfo_viewable()


# -- review queue ------------------------------------------------------------------

def test_review_approve_execute_and_undo(app):
    p = waiting(app, proposed="Notes.txt")
    app.show_review()
    app._set_entry(app._name_entry, "Meeting_Notes.txt")
    app._approve_selected()
    assert p.status == APPROVED and p.source_path.exists()  # approval alone moves nothing
    app._execute_approved_proposals()
    target = app.target / "Meeting_Notes.txt"
    assert wait(app, lambda: "Moved 1 file" in texts(app._review_status), 5)
    assert target.exists() and not p.source_path.exists()
    assert app.history_manager.get_history()[0].confidence == 0.5

    app.show_history()
    app._history_panels[0].table.activate_action(p.operation_id, 0)
    assert wait(app, lambda: p.source_path.exists() and not app._undoing, 5)
    row = app._history_panels[0].table.rows[0]
    assert row.cells[-1].text == "Undone" and row.cells[-1].actions == []
    assert not target.exists()


def test_review_asks_for_a_folder_and_accepts_the_chosen_one(app, monkeypatch):
    p = waiting(app, folder=False)
    app.show_review()
    app._approve_selected()
    assert p.status == PENDING and "folder" in texts(app._review_status)
    monkeypatch.setattr("app.screens.review.filedialog.askdirectory", lambda **kw: str(app.target))
    app._choose_proposal_folder(p.id)
    app._approve_selected()
    assert p.status == APPROVED and p.destination_dir == app.target


def test_reject_leaves_the_file_and_the_queue_moves_on(app):
    first, second = waiting(app, "a.txt"), waiting(app, "b.txt")
    app.show_review()
    app._select_review(first.id)
    app._reject_selected()
    assert first.source_path.exists()
    assert [r.key for r in app._queue.table.rows] == [second.id] and app._selected_review == second.id
    assert app._nav["Review queue"]._count == 1


def test_a_typed_name_survives_a_refresh(app):
    p = waiting(app)
    app.show_review()
    app._set_entry(app._name_entry, "Typing.txt")
    waiting(app, "later.txt")
    app._refresh_review_queue()
    assert app._name_entry.get() == "Typing.txt" and app._selected_review == p.id


def test_queue_can_be_sorted(app):
    waiting(app, "b.txt", confidence=0.2)
    waiting(app, "a.txt", confidence=0.7)
    app.show_review()
    names = lambda: [r.cells[0].text for r in app._queue.table.rows]  # noqa: E731
    app._sort.choose("Name")
    assert names() == ["a.txt", "b.txt"]
    app._sort.choose("Least sure")
    assert names() == ["b.txt", "a.txt"]


def test_a_failed_move_is_explained(app):
    p = waiting(app)
    app.show_review()
    app._approve_selected()
    p.source_path.unlink()
    app._execute_approved_proposals()
    assert wait(app, lambda: "could not be moved" in texts(app._review_status), 5)
    assert "last attempt" in texts(app._editor_reason)


# -- rules and preview plan --------------------------------------------------------

def test_rules_are_saved_switched_and_deleted(app):
    app.show_rules()
    app._save_rule_from_ui()
    assert "Write an instruction first" in texts(app._rule_status)
    app._instruction_var.set("Organize invoices by company and year")
    app._save_rule_from_ui()
    rule, = app.rule_manager.get_all_rules()
    table = app._rules_list.table
    table.activate_action(rule.id, 0)
    assert app.rule_manager.get_all_rules()[0].enabled is False
    assert table.rows[0].cells[1].actions[0].text == "Off"
    table.activate_action(rule.id, 1)
    assert app.rule_manager.get_all_rules()  # asks first
    app._dialog.confirm.invoke()
    assert app.rule_manager.get_all_rules() == [] and table.rows == []


def test_plan_is_created_from_the_watched_folder(app):
    (app.downloads / "invoice.txt").write_text("INVOICE\nInvoice number: 42\nTotal amount due: $10\nBill to: Contoso")
    app.show_rules()
    app._instruction_var.set("Organize invoices by company and year")
    app._generate_plan_from_ui()
    assert wait(app, lambda: app._current_page == "Preview plan", 20)
    assert [r.cells[0].text for r in app._plan_list.table.rows] == ["invoice.txt"]
    assert (app.downloads / "invoice.txt").exists()


def test_plan_actions_work_on_the_row_and_in_the_toolbar(app):
    plan = plan_for(app, "a.pdf", "b.pdf")
    first, second = plan.items
    table = app._plan_list.table
    assert app._plan_stats.values() == ["2", "0"]
    assert "Low confidence (72%)" in texts(table)
    table.activate_action(first.item_id, 2)
    assert first.status == PlanItemStatus.APPROVED and app._plan_stats.values() == ["1", "1"]
    app._select_plan_item(second.item_id)
    app._plan_tools[1].invoke()
    assert second.status == PlanItemStatus.REJECTED
    app._execute_plan_batch()
    assert wait(app, lambda: app._current_page == "History & undo", 5)
    assert (app.target / "New_a.pdf").exists() and (app.downloads / "b.pdf").exists()


def test_plan_target_can_be_changed_and_the_plan_cancelled(app, monkeypatch, tmp_path):
    plan = plan_for(app, "a.pdf")
    monkeypatch.setattr("app.screens.preview.filedialog.askdirectory", lambda **kw: str(tmp_path / "Other"))
    app._plan_tools[0].invoke()
    assert plan.items[0].proposed_destination == tmp_path / "Other"
    app._plan_cancel.invoke()
    assert app._current_plan is None and app._plan_list.table.rows == [] and (app.downloads / "a.pdf").exists()


def test_a_failed_batch_stays_on_the_plan_with_the_reason(app):
    plan = plan_for(app, "a.pdf")
    (app.downloads / "a.pdf").unlink()
    app._approve_all_plan_items()
    app._execute_plan_batch()
    assert wait(app, lambda: plan.items[0].status == PlanItemStatus.FAILED and "could not be moved" in texts(app._plan_summary_label), 5)
    assert app._current_page == "Preview plan" and app._plan_list.table.rows[0].cells[2].sub


def test_executing_a_plan_takes_the_file_out_of_the_review_queue(app):
    waiting(app, "a.pdf")
    plan_for(app, "a.pdf")
    app._approve_all_plan_items()
    app._execute_plan_batch()
    assert wait(app, lambda: app._current_page == "History & undo", 5)
    assert app._open_proposals() == [] and app._nav["Review queue"]._count == 0


# -- history and activity ----------------------------------------------------------

def test_history_groups_days_and_shows_older_moves_on_request(app, monkeypatch):
    monkeypatch.setattr("app.screens.history._STEP", 2)
    app._history_limit = 2
    records = [moved(app, f"{i}.pdf", f"New_{i}.pdf") for i in range(3)]
    yesterday = datetime.fromisoformat(records[0].timestamp) - timedelta(days=1)
    records[0] = records[0].model_copy(update={"timestamp": yesterday.isoformat()})
    monkeypatch.setattr(app.history_manager, "get_history", lambda: records[::-1])
    app.show_history()
    app.update()
    assert [texts(p.title) for p in app._history_panels] == ["Today"] and app._more_button.winfo_manager()
    app._more_button.invoke()
    app.update()
    assert [texts(p.title) for p in app._history_panels] == ["Today", "Yesterday"]
    assert not app._more_button.winfo_manager()


def test_an_undo_that_fails_says_why(app):
    record = moved(app)
    Path(record.destination_path).unlink()
    app.show_history()
    app._undo_operation(record.operation_id)
    assert wait(app, lambda: app._toast_box is not None, 5)
    assert app._events[0].label == "Error"


def test_activity_log_is_newest_first_filtered_and_limited(app):
    app.show_activity()
    app._log_move("DOC-1.pdf", app.target / "Bill.pdf")
    app._log_raw("ERROR: Disk is full")
    app._refresh_event_log()
    labels = lambda: [r.cells[1].text for r in app._events_list.table.rows]  # noqa: E731
    assert labels() == ["Error", "Moved", "Renamed"]
    app._event_filter.choose("Moved")
    assert labels() == ["Moved"]
    for i in range(600):
        app._add_event("Info", "neutral", "", str(i))
    assert len(app._events) == 500


def test_new_events_do_not_move_a_list_that_is_being_read(app):
    app.show_activity()
    for i in range(100):
        app._add_event("Info", "neutral", "", f"event {i}")
    app._refresh_event_log()
    app.update()
    table = app._events_list.table
    table.scroll_by(20)
    first = lambda: next(r.key for r, l in zip(table.rows, table._laid) if l.top + l.height > table._top)  # noqa: E731,E741
    before = first()
    app._add_event("Info", "neutral", "", "new")
    app._refresh_event_log()
    assert first() == before and app._live_button._text != "Live"
    app._live_button.invoke()
    assert not table.scrolled


def test_messages_from_other_threads_reach_the_window(app):
    thread = threading.Thread(target=lambda: app._post(app._log_raw, "[Test] hello"))
    thread.start()
    thread.join()
    assert wait(app, lambda: app._events and app._events[0].detail == "hello", 2)


# -- settings and dialogs ----------------------------------------------------------

def test_settings_are_saved_and_only_what_changed(app, tmp_path):
    app.show_settings()
    app.auto_switch.toggle()
    app._set_entry(app.sorted_entry, str(tmp_path / "New"))
    app.save_settings()
    saved = json.loads(Path(os.environ["SORTSENSE_SETTINGS_FILE"]).read_text())
    assert saved["sorted_base_dir"] == str(tmp_path / "New") and "auto_organize" in saved and "watch_dirs" not in saved
    assert "Settings saved" in texts(app._settings_status)
    assert app._manual_dest_var.get() == str(tmp_path / "New")
    wait(app)


def test_an_invalid_setting_is_refused_with_the_reason(app):
    app.show_settings()
    app.ai_switch.toggle()
    app._set_entry(app.host_entry, "localhost")
    app.save_settings()
    assert "Not saved" in texts(app._settings_status) and "http://" in texts(app._settings_status)
    assert settings.enable_ai is False


def test_watched_folders_can_be_added_and_removed(app, monkeypatch, tmp_path):
    extra = tmp_path / "Scans"
    extra.mkdir()
    app.show_settings()
    monkeypatch.setattr("app.screens.settings.filedialog.askdirectory", lambda **kw: str(extra))
    app.browse_watch_directory()
    app.save_settings()
    assert settings.watched_dirs == {app.downloads.resolve(), extra.resolve()}
    app._remove_folder(app._typed_folders().index(str(extra.resolve())))
    app.save_settings()
    assert settings.watched_dirs == {app.downloads.resolve()}
    wait(app)


def test_welcome_is_shown_once_and_closes_with_get_started(app, tmp_path):
    marker = tmp_path / "data" / ".first_run_completed"
    dialog = app._show_welcome_dialog(marker)
    app.update()
    assert app._current_page == "Overview" and dialog.winfo_exists() and not marker.exists()
    dialog.first.invoke()
    assert marker.exists() and not dialog.winfo_exists()


def test_help_opens_and_closes(app):
    dialog = app._show_help()
    app.update()
    assert dialog.winfo_ismapped()
    dialog.first.invoke()
    assert not dialog.winfo_exists()


# -- layout ------------------------------------------------------------------------

@pytest.mark.parametrize("width, height", [(960, 640), (1080, 756), (1600, 900)])
def test_screens_fit_the_window(app, width, height):
    for i in range(8):
        waiting(app, f"a_really_long_file_name_with_many_words_{i}_final_version_signed.pdf")
        moved(app, f"DOC-{i}.pdf", f"Another_quite_long_name_for_a_document_{i}.pdf")
    app.geometry(f"{width}x{height}")
    wait(app, seconds=0.3)
    right = app.winfo_rootx() + app.winfo_width()
    for show in SCREENS.values():
        getattr(app, show)()
        wait(app)
        todo = [app.frames[app._current_page]]
        while todo:
            widget = todo.pop()
            todo += widget.winfo_children()
            if widget.winfo_viewable():
                assert widget.winfo_rootx() + widget.winfo_width() <= right + 1, widget


def test_inspector_moves_below_the_list_in_a_narrow_window(app):
    app.geometry("1300x756")
    wait(app, seconds=0.3)
    assert int(app._side.grid_info()["column"]) == 1
    app.geometry("960x640")
    assert wait(app, lambda: int(app._side.grid_info()["column"]) == 0, 3)


def test_short_texts_stay_on_one_line_when_the_display_scaling_changes(app):
    app.show_rules()
    hint = app._rules_list.hint
    try:
        for scaling in (1.25, 1.5, 2.0, 1.0):
            ctk.set_widget_scaling(scaling)
            wait(app)
            assert len(hint.canvas.find_all()) == 1, scaling
    finally:
        ctk.set_widget_scaling(1.0)


def test_long_names_keep_their_extension(app):
    width = 90
    lines = ui.wrap(lambda t: app._stats.measure(t, "body"), "a_very_long_name_" * 12 + "final.pdf", width, 3)
    assert len(lines) == 3 and lines[-1].endswith("final.pdf")
    assert all(app._stats.measure(line, "body") <= width for line in lines)


def test_table_can_be_used_with_the_keyboard(app):
    chosen = []
    table = Table(app, [Column("Name", 100, 1)], on_select=chosen.append)
    table.set_rows([Row(i, [Cell(str(i))]) for i in range(5)], 0)
    table._cursor = 0
    table._move(1)
    table._move(10)
    assert chosen == [1, 4] and table.selected == 4


# -- assets ------------------------------------------------------------------------

def test_every_icon_is_bundled_and_used_names_exist():
    root = Path(__file__).parent.parent
    for name, file in ui._ICONS.items():
        assert get_resource_path(f"assets/icons/{file}").is_file(), name
    assert (root / "assets" / "icons" / "LICENSE").is_file()
    spec = (root / "sortsense.spec").read_text(encoding="utf-8")
    assert "('assets', 'assets')" in spec and "'PIL._tkinter_finder'" in spec  # without it the packaged app cannot start


def test_the_interface_has_no_web_addresses_to_load_and_no_emoji():
    root = Path(__file__).parent.parent / "app"
    for path in (root / "gui.py", root / "ui_kit.py", root / "ui_table.py", *(root / "screens").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"https?://", source), path
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", source), path
