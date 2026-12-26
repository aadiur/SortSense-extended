"""Words, dates and small widgets shared by the screens."""

import re
import sys
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageGrab, ImageTk

from app import ui_kit as ui
from app.config import settings

NONE = "—"


def words(value: str) -> str:
    return value.replace("_", " ").capitalize()


def plural(count: int, noun: str = "file") -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def crumbs(path: Path | str) -> str:
    """'C:\\Users\\me\\Documents\\Utilities' -> 'Documents / Utilities'. Other places are shown in full."""
    path = Path(path)
    try:
        parts = path.relative_to(Path.home()).parts
    except ValueError:
        parts = [p.strip("\\/") or p for p in path.parts]
    return " / ".join(parts) or "Home"


def looks_like(evidence: list[str]) -> str:
    """'Looks like Agreement: party' -> 'Looks like an agreement'. Other evidence is shown as it is."""
    first = evidence[0] if evidence else ""
    match = re.match(r"Looks like (.+?):", first)
    if not match:
        return first
    kind = match[1].lower()
    article = "" if kind.endswith("s") else "an " if kind[0] in "aeiou" else "a "
    return f"Looks like {article}{kind}"


@lru_cache(maxsize=20000)
def local_time(timestamp: str) -> datetime | None:
    """History is stored in UTC; people read local time."""
    try:
        return datetime.fromisoformat(timestamp).astimezone()
    except (ValueError, OSError, OverflowError):  # Windows refuses dates before 1970
        return None


def day_name(when: datetime | None, today: date | None = None) -> str:
    if when is None:
        return "Unknown date"
    today = today or datetime.now().date()
    if when.date() == today:
        return "Today"
    if when.date() == today - timedelta(days=1):
        return "Yesterday"
    return f"{when:%B} {when.day}, {when.year}"


def short_time(when: datetime | None) -> str:
    """Time for today, otherwise the day. For narrow columns."""
    if when is None:
        return NONE
    name = day_name(when)
    return f"{when:%H:%M}" if name == "Today" else name if name == "Yesterday" else f"{when.day} {when:%b}"


def file_size(path: Path) -> str:
    try:
        size = path.stat().st_size
    except OSError:
        return "File not found"
    for unit in ("bytes", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def why_review(proposal) -> tuple[str, str]:
    """Why a file is waiting: a few words for the list, and the full explanation."""
    limit = settings.confidence_threshold
    kind = looks_like(proposal.evidence)
    said = [w.removeprefix("Validation: ") for w in proposal.warnings
            if not w.startswith(("Confidence ", "Not confident enough"))]
    if proposal.error:
        return "Could not be moved", f"The last attempt to move this file failed. {proposal.error}"
    if any(w.startswith("Could not read content") for w in said):
        short = "Content could not be read"
    elif any(w.startswith("Several folders fit") for w in said):
        short = "Several folders fit"
    elif proposal.destination_dir is None:
        short = "No matching folder"
    elif proposal.confidence < limit:
        short = "Low confidence"
    elif said:
        short = "Please confirm"
    else:
        short = "Waiting for approval"

    sentences = []
    if proposal.destination_dir is None:
        sentences.append("No rule or folder matches this file, so you need to choose where it goes.")
    if kind:
        sentences.append(f"{kind}.")
    if proposal.confidence < limit:
        sentences.append(f"SortSense is {proposal.confidence:.0%} sure. Files below {limit:.0%} wait for your decision.")
    elif not settings.auto_organize:
        sentences.append("Automatic moving is turned off in Settings.")
    sentences += [w if w.endswith(".") else f"{w}." for w in said]
    return short, " ".join(sentences) or "This file is waiting for your approval."


class Stats(ui.Drawn):
    """Strip of numbers in equal columns: (label, value, note, colour of the note)."""

    def __init__(self, parent, columns: int):
        self._items = [("", "", "", ui.COLOR_TEXT_SOFT)] * columns
        super().__init__(parent, width=300, height=88)
        self._draw()

    def set(self, *items):
        if list(items) != self._items:
            self._items = list(items)
            self._draw()

    def values(self) -> list[str]:
        return [item[1] for item in self._items]

    def paint(self, width: int, height: int):
        self.draw_box(0, 0, width, height, ui.RADIUS_PANEL, fill=ui.COLOR_PANEL, border=ui.COLOR_BORDER)
        step = width / len(self._items)
        for i, (label, value, note, color) in enumerate(self._items):
            x = step * i + self.px(17)
            if i:
                self.canvas.create_rectangle(round(step * i), self.px(8), round(step * i) + max(1, self.px(1)),
                                             height - self.px(8), width=0, fill=self.color(ui.COLOR_DIVIDER))
            self.draw_text(x, self.px(19), label, "body")
            self.draw_text(x, self.px(45), value, "metric")
            self.draw_text(x, self.px(67), note, "label", color)


class Dialog(ui.Drawn):
    """
    Modal card over the current screen. Put widgets into ``body``; ``close`` ends it.
    Tk has no translucent widgets, so the dimmed screen behind the card is a picture of it.
    """

    INSET = 24

    def __init__(self, app, width: int = 420, on_close=None):
        self._app, self._on_close = app, on_close
        self._card_width = width
        self._shade = self._picture(app)
        self._shade_image = None
        super().__init__(app, width=10, height=10)
        self.grid(row=1, column=1, sticky="nsew")
        self.body = ctk.CTkFrame(self, fg_color=ui.COLOR_PANEL, bg_color=ui.COLOR_PANEL, corner_radius=0,
                                 width=width - 2 * self.INSET, height=0)
        self.body.grid_columnconfigure(0, weight=1, minsize=width - 2 * self.INSET)
        self.body.place(relx=0.5, rely=0.5, anchor="center")
        self.body.bind("<Configure>", lambda _e: self._draw())
        self.first = None  # control that holds the focus
        self._before = app.focus_get()
        self._escape = app.bind("<Escape>", lambda _e: self.close(), add="+")
        self._trap = app.bind("<FocusIn>", self._keep_focus, add="+")
        self.tk.call("raise", self._w)
        self._draw()
        self.after(30, self._take_input)

    @staticmethod
    def _picture(app) -> Image.Image | None:
        area = app.main
        try:
            app.update()  # the screen may have changed just now
            if app.focus_displayof() is None or not area.winfo_viewable():
                return None  # another window may be in front
            x, y = area.winfo_rootx() - app.inset_px(), area.winfo_rooty()
            box = (x, y, app.winfo_rootx() + app.winfo_width(), app.winfo_rooty() + app.winfo_height())
            options = {"all_screens": True} if sys.platform == "win32" else {}
            picture = ImageGrab.grab(box, **options).convert("RGB")
            return Image.blend(picture, Image.new("RGB", picture.size, "#000000"), 0.4)
        except Exception:  # no permission or no support for screen pictures: use a plain backdrop
            return None

    def paint(self, width: int, height: int):
        if self._shade is not None and self._shade.size == (width, height):
            self._shade_image = self._shade_image or ImageTk.PhotoImage(self._shade, master=self)
            self.canvas.create_image(0, 0, anchor="nw", image=self._shade_image)
        else:
            self.canvas.create_rectangle(0, 0, width, height, width=0, fill=self.color(("#999999", "#08090B")))
        if hasattr(self, "body"):
            inset = 2 * self.px(self.INSET)
            card_width, card_height = self.body.winfo_reqwidth() + inset, self.body.winfo_reqheight() + inset
            self.draw_box(round((width - card_width) / 2), round((height - card_height) / 2), card_width, card_height,
                          ui.RADIUS_DIALOG, fill=ui.COLOR_PANEL, border=ui.COLOR_BORDER)

    def _take_input(self):
        if not self.winfo_exists():
            return
        try:
            self.grab_set()
        except Exception:
            pass  # the window is not visible yet
        if self.first is not None:
            self.first.focus_set()

    def _keep_focus(self, event):
        """Tab stays inside the dialog."""
        if self.first is not None and event.widget is not self._app and not str(event.widget).startswith(str(self)):
            self.first.focus_set()

    def close(self):
        if not self.winfo_exists():
            return
        self._app.unbind("<Escape>", self._escape)
        self._app.unbind("<FocusIn>", self._trap)
        self.grab_release()
        self.destroy()
        if self._before is not None and self._before.winfo_exists():
            self._before.focus_set()
        if self._on_close:
            self._on_close()
