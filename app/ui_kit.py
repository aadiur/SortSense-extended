"""
SortSense design system: palette, type, icons and the controls every screen is built from.

Every colour is a (light, dark) pair. Controls draw themselves on a canvas at the exact size of
the display scaling, and draw again when the appearance or the scaling changes. All sizes are
logical pixels at 100% scaling.
"""

import re
import tkinter as tk
from functools import lru_cache
from tkinter import font as tkfont

import customtkinter as ctk
from customtkinter.windows.widgets.core_widget_classes import CTkBaseClass
from PIL import Image, ImageDraw, ImageTk

from app.resources import get_resource_path

# -------------------------------------------------------------------
# Palette
# -------------------------------------------------------------------

COLOR_BG = ("#FFFFFF", "#121417")
COLOR_PANEL = ("#FFFFFF", "#191C21")
COLOR_HOVER = ("#F8F9FA", "#22262D")          # also table headers
COLOR_SELECTED = ("#EEEEF0", "#2D333D")
COLOR_BORDER = ("#DADCE0", "#393F49")
COLOR_DIVIDER = ("#E8E9EC", "#30353D")
COLOR_TEXT = ("#101114", "#F4F5F7")
COLOR_TEXT_SOFT = ("#565B64", "#B2BAC6")
COLOR_TEXT_MUTED = ("#636A75", "#A2ACBA")
COLOR_PRIMARY = ("#164CDE", "#2456D6")
COLOR_PRIMARY_HOVER = ("#103AB7", "#295DE1")
COLOR_ON_PRIMARY = ("#FFFFFF", "#FFFFFF")
COLOR_ACCENT = ("#164CDE", "#92B4FF")         # active tab, focus, links
COLOR_SUCCESS = ("#10723A", "#6DDE99")
COLOR_SUCCESS_DOT = ("#16A34A", "#4ADE80")
COLOR_REVIEW = ("#995000", "#FFBF61")
COLOR_REVIEW_DOT = ("#ED9800", "#FFB545")
COLOR_ERROR = ("#B4232C", "#FF9098")
COLOR_DISABLED = ("#737983", "#9198A4")
COLOR_DISABLED_FILL = ("#F0F1F3", "#292D34")
COLOR_LOGO = ("#090909", "#F5F5F5")
COLOR_LOGO_LETTER = ("#FFFFFF", "#111111")

# What happened to a file -> colour of its dot
DOTS = {"success": COLOR_SUCCESS_DOT, "review": COLOR_REVIEW_DOT, "info": COLOR_ACCENT,
        "error": COLOR_ERROR, "neutral": COLOR_DISABLED}

# -------------------------------------------------------------------
# Type and shape
# -------------------------------------------------------------------

# role -> (size, line height, weight)
TYPE = {
    "title": (20, 26, "bold"),
    "metric": (18, 24, "semibold"),
    "heading": (16, 22, "semibold"),
    "wordmark": (14, 20, "semibold"),
    "strong": (13, 18, "semibold"),
    "body": (13, 18, "regular"),
    "label": (12, 16, "regular"),
    "hint": (11, 16, "regular"),
}

RADIUS_PANEL, RADIUS_CONTROL, RADIUS_NAV, RADIUS_ROW, RADIUS_DIALOG = 8, 6, 5, 4, 12
CONTROL_HEIGHT = 32

_FAMILIES = ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Noto Sans", "Inter", "DejaVu Sans")


def _store(widget, name: str) -> dict:
    """Fonts and images belong to one Tk window, so they are kept on it."""
    return vars(widget._root()).setdefault(f"_ui_{name}", {})


def _family(widget, weight: str) -> tuple[str, str]:
    """Family and Tk weight for a role. Segoe UI Semibold is a family of its own on Windows."""
    known = _store(widget, "families")
    if not known:
        installed = set(tkfont.families(widget._root()))
        base = next((f for f in _FAMILIES if f in installed), "TkDefaultFont")
        semibold = f"{base} Semibold"
        known.update(regular=(base, "normal"), bold=(base, "bold"),
                     semibold=(semibold, "normal") if semibold in installed else (base, "bold"))
    return known[weight]


def ctk_font(widget, role: str = "body") -> ctk.CTkFont:
    size, _, weight = TYPE[role]
    family, tk_weight = _family(widget, weight)
    return ctk.CTkFont(family=family, size=size, weight=tk_weight)


def tk_font(widget, role: str, scale: float) -> tkfont.Font:
    fonts = _store(widget, "fonts")
    pixels = max(1, round(TYPE[role][0] * scale))
    if (role, pixels) not in fonts:
        family, weight = _family(widget, TYPE[role][2])
        fonts[role, pixels] = tkfont.Font(root=widget._root(), family=family, size=-pixels, weight=weight)
    return fonts[role, pixels]


def wrap(measure, text: str, width: int, limit: int = 6) -> list[str]:
    """Lines of *text* no wider than *width*, broken at spaces and at the joints of file names and paths."""
    lines = []
    for paragraph in str(text).split("\n"):
        line = ""
        for piece in re.findall(r"[^\s_\-/\\]*[\s_\-/\\]+|[^\s_\-/\\]+", paragraph):
            while True:
                if measure((line + piece).rstrip()) <= width:
                    line += piece
                    break
                if line.strip():
                    lines.append(line.rstrip())
                    line, piece = "", piece.lstrip()
                    continue
                cut = max(1, next((n for n in range(len(piece), 0, -1) if measure(piece[:n]) <= width), 1))
                if cut >= len(piece):
                    line = piece
                    break
                lines.append(piece[:cut])
                piece = piece[cut:]
        lines.append(line.rstrip())
    if len(lines) > limit:  # keep the end: it holds the extension or the last folder
        last = lines[-1]
        while len(last) > 1 and measure("…" + last) > width:
            last = last[1:]
        lines = lines[:limit - 1] + ["…" + last]
    return lines


# -------------------------------------------------------------------
# Icons and shapes
# -------------------------------------------------------------------

# name used in the app -> Lucide file in assets/icons
_ICONS = {name: f"{name}.png" for name in (
    "layout-grid", "folder", "layers", "plan", "history", "trend", "settings", "sun", "moon", "monitor",
    "panel-left", "search", "circle-help", "info", "sliders-horizontal", "arrow-up-right", "arrow-right",
    "chevron-down", "chevron-right", "funnel", "file", "file-text", "file-word", "file-spreadsheet", "image",
    "undo", "rotate-ccw", "refresh-cw", "pencil", "x", "check", "trash-2", "triangle-alert", "folder-plus")}

_FILE_ICONS = {
    "file-text": {".txt", ".md", ".rtf", ".csv"},
    "file-word": {".doc", ".docx", ".odt"},
    "file-spreadsheet": {".xls", ".xlsx", ".ods"},
    "image": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic"},
}


def file_icon(name: str) -> str:
    dot = name.rfind(".")
    suffix = name[dot:].lower() if dot > 0 else ""
    return next((icon_name for icon_name, suffixes in _FILE_ICONS.items() if suffix in suffixes), "file")


@lru_cache(maxsize=None)
def _mask(name: str) -> Image.Image:
    return Image.open(get_resource_path(f"assets/icons/{_ICONS[name]}")).convert("RGBA").getchannel("A")


def _draw(name: str, color: str, pixels: int) -> Image.Image:
    image = Image.new("RGBA", (pixels, pixels), color)
    image.putalpha(_mask(name).resize((pixels, pixels), Image.LANCZOS))
    return image


def _box(width: int, height: int, radius: float, fill: str | None, border: str | None, line: int) -> Image.Image:
    """Rounded rectangle with smooth corners."""
    k = 4
    image = Image.new("RGBA", (width * k, height * k), (fill or border or "#000000") + "00")
    ImageDraw.Draw(image).rounded_rectangle((0, 0, width * k - 1, height * k - 1), radius * k,
                                            fill=fill, outline=border, width=line * k)
    return image.resize((width, height), Image.BOX)


def _corner(name: str, size: int, line: int, outside: str, border: str) -> Image.Image:
    """One corner of a rounded panel whose border runs just outside the picture."""
    k, whole = 4, 2 * (size + line)
    mask = Image.new("L", (whole * k, whole * k), 255)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, whole * k - 1, whole * k - 1), (size + line) * k, fill=0)
    picture = Image.new("RGBA", mask.size, border + "00")
    ImageDraw.Draw(picture).rounded_rectangle((0, 0, whole * k - 1, whole * k - 1), (size + line) * k, outline=border, width=line * k)
    picture.paste(Image.new("RGBA", mask.size, outside), mask=mask)
    picture = picture.resize((whole, whole), Image.BOX)
    x, y = line if "w" in name else whole - line - size, line if "n" in name else whole - line - size
    return picture.crop((x, y, x + size, y + size))


def blend(color: tuple[str, str], share: float, base: tuple[str, str] = COLOR_PANEL) -> tuple[str, str]:
    """*share* of a colour over a background, for the light and dark theme."""
    def mix(a: str, b: str) -> str:
        return "#" + "".join(f"{round(int(a[i:i + 2], 16) * share + int(b[i:i + 2], 16) * (1 - share)):02x}"
                             for i in (1, 3, 5))
    return mix(color[0], base[0]), mix(color[1], base[1])


# -------------------------------------------------------------------
# Window-wide behaviour
# -------------------------------------------------------------------

def install(root) -> None:
    """Mouse wheel routing, and focus rings that only appear for the keyboard."""
    state = _store(root, "input")
    state["keyboard"] = False

    def used(keyboard: bool):
        def handler(_event):
            state["keyboard"] = keyboard
        return handler

    root.bind_all("<Key>", used(True), add="+")
    root.bind_all("<Button>", used(False), add="+")

    def wheel(event, steps: float):
        widget = event.widget
        if isinstance(widget, str) or not hasattr(widget, "master"):
            return
        while widget is not None:
            scroll = getattr(type(widget), "scroll_by", None)
            if scroll and scroll(widget, steps):
                return
            widget = widget.master

    root.bind_all("<MouseWheel>", lambda e: wheel(e, -e.delta / 120 if abs(e.delta) >= 30 else -e.delta), add="+")
    root.bind_all("<Button-4>", lambda e: wheel(e, -1), add="+")
    root.bind_all("<Button-5>", lambda e: wheel(e, 1), add="+")

    def reveal(event):
        """Moving through the controls with Tab scrolls to the one that has the focus."""
        widget = event.widget
        if not state["keyboard"] or isinstance(widget, str):
            return
        area = widget
        while area is not None and not isinstance(area, ScrollArea):
            area = getattr(area, "master", None)
        if area is not None:
            area.reveal(widget)

    root.bind_all("<FocusIn>", reveal, add="+")


class Tooltip:
    """One small label under the pointer, shown after a short rest."""

    def __init__(self, widget):
        self._widget, self._window, self._job, self._text = widget, None, None, ""
        widget.bind("<Destroy>", lambda _e: self.hide(), add="+")

    def show(self, text: str, x: int, y: int, delay: int = 500):
        if text == self._text:
            return
        self.hide()
        self._text = text
        if text:
            self._job = self._widget.after(delay, self._open, x, y)

    def hide(self):
        if self._job:
            self._widget.after_cancel(self._job)
        if self._window:
            self._window.destroy()
        self._window = self._job = None
        self._text = ""

    def _open(self, x: int, y: int):
        self._job = None
        scale = ctk.ScalingTracker.get_widget_scaling(self._widget.master)
        index = 1 if ctk.get_appearance_mode() == "Dark" else 0
        self._window = window = tk.Toplevel(self._widget, bg=COLOR_BORDER[index])
        window.wm_overrideredirect(True)
        tk.Label(window, text=self._text, justify="left", bg=COLOR_PANEL[index], fg=COLOR_TEXT[index],
                 font=tk_font(self._widget, "label", scale), padx=round(8 * scale), pady=round(4 * scale),
                 wraplength=round(380 * scale)).pack(padx=1, pady=1)
        window.update_idletasks()
        x = min(x, window.winfo_screenwidth() - window.winfo_reqwidth() - 4)
        window.wm_geometry(f"+{max(0, x)}+{y}")


def popup_menu(widget, items: list[tuple[str, object]], current=None, align: str = "left") -> tk.Menu:
    """Menu below *widget*, or above it near the bottom of the window. Items are (text, command); the one named *current* is ticked."""
    index = 1 if ctk.get_appearance_mode() == "Dark" else 0
    scale = ctk.ScalingTracker.get_widget_scaling(widget)
    menu = tk.Menu(widget, tearoff=0, bd=1, relief="solid", activeborderwidth=0,
                   bg=COLOR_PANEL[index], fg=COLOR_TEXT[index], font=tk_font(widget, "body", scale),
                   activebackground=COLOR_SELECTED[index], activeforeground=COLOR_TEXT[index],
                   selectcolor=COLOR_ACCENT[index])
    menu.chosen = tk.StringVar(menu, value=current if current is not None else "")
    for text, command in items:
        if current is None:
            menu.add_command(label=text, command=command)
        else:
            menu.add_radiobutton(label=text, command=command, variable=menu.chosen, value=text)
    menu.update_idletasks()  # its size is known after this
    x = widget.winfo_rootx() + (widget.winfo_width() - menu.winfo_reqwidth() if align == "right" else 0)
    y, window = widget.winfo_rooty() + widget.winfo_height() + 2, widget.winfo_toplevel()
    if y + menu.winfo_reqheight() > window.winfo_rooty() + window.winfo_height():
        y = widget.winfo_rooty() - menu.winfo_reqheight() - 2
    try:
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()
    return menu


# -------------------------------------------------------------------
# Drawn controls
# -------------------------------------------------------------------

class Drawn(CTkBaseClass):
    """Widget that paints itself on a canvas. Subclasses implement paint(width, height) in real pixels."""

    def __init__(self, parent, width: float = 10, height: float = 10, focusable: bool = False):
        super().__init__(parent, width=width, height=height)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, takefocus=focusable, width=1, height=1)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.tooltip = Tooltip(self.canvas)
        self._refs: list = []
        self._focused = False
        if focusable:
            self.canvas.bind("<FocusIn>", lambda _e: self._on_focus(True))
            self.canvas.bind("<FocusOut>", lambda _e: self._on_focus(False))

    # -- helpers for painting ------------------------------------------------
    def px(self, value: float) -> int:
        return round(value * self._get_widget_scaling())

    def color(self, pair) -> str:
        return self._apply_appearance_mode(pair)

    def font(self, role: str) -> tkfont.Font:
        return tk_font(self, role, self._get_widget_scaling())

    def measure(self, text: str, role: str) -> int:
        """Width of a text in real pixels."""
        widths = _store(self, "widths")
        key = (role, round(self._get_widget_scaling() * 100), text)
        if key not in widths:
            if len(widths) > 20000:
                widths.clear()
            widths[key] = self.font(role).measure(text)
        return widths[key]

    def image(self, key: tuple, make) -> ImageTk.PhotoImage:
        images = _store(self, "images")
        if key not in images:
            if len(images) > 800:
                images.clear()  # those on screen are still held by their widgets
            images[key] = ImageTk.PhotoImage(make(), master=self._root())
        self._refs.append(images[key])
        return images[key]

    def draw_icon(self, x: float, y: float, name: str, color=COLOR_TEXT, size: int = 16, **kw):
        """Icon centred on x, y."""
        pixels, tint = self.px(size), self.color(color)
        kw.setdefault("anchor", "center")
        self.canvas.create_image(round(x), round(y), image=self.image((name, tint, pixels), lambda: _draw(name, tint, pixels)), **kw)

    def draw_box(self, x: int, y: int, width: int, height: int, radius: float, fill=None, border=None, line: int = 1):
        if width < 2 or height < 2:
            return
        fill, border = fill and self.color(fill), border and self.color(border)
        line = max(1, int(line * self._get_widget_scaling())) if border else 0  # never thicker than the space around it
        key = ("box", width, height, self.px(radius), fill, border, line)
        self.canvas.create_image(x, y, anchor="nw", image=self.image(
            key, lambda: _box(width, height, self.px(radius), fill, border, line)))

    def draw_corners(self, width: int, height: int, radius: float, outside, border, top: bool, bottom: bool):
        """Round off the corners of what is already painted, where a square canvas fills a rounded panel."""
        size, line = self.px(radius), max(1, int(self._get_widget_scaling()))
        colors = self.color(outside), self.color(border)
        for name, x, y, wanted in (("nw", 0, 0, top), ("ne", width, 0, top), ("sw", 0, height, bottom), ("se", width, height, bottom)):
            if wanted:
                self.canvas.create_image(x, y, anchor=name, image=self.image(
                    ("corner", name, size, line, *colors), lambda name=name: _corner(name, size, line, *colors)))

    def draw_dot(self, x: float, y: float, color, size: int = 7):
        pixels = self.px(size)
        self.draw_box(round(x - pixels / 2), round(y - pixels / 2), pixels, pixels, size / 2, fill=color)

    def draw_text(self, x: float, y: float, text: str, role: str = "body", color=COLOR_TEXT, anchor: str = "w"):
        self.canvas.create_text(round(x), round(y), text=text, font=self.font(role), fill=self.color(color), anchor=anchor)

    # -- life cycle ----------------------------------------------------------
    def _draw(self, no_color_updates: bool = False):
        if not hasattr(self, "canvas") or not hasattr(self, "_refs"):
            return
        old, self._refs = self._refs, []
        self.canvas.delete("all")
        self.canvas.configure(bg=self.color(self._bg_color))
        self.paint(self.px(self._current_width), self.px(self._current_height))
        del old

    def paint(self, width: int, height: int):
        pass

    def _update_dimensions_event(self, event):
        # CustomTkinter skips changes below one logical pixel. At 125 % that leaves out borders.
        scale = self._get_widget_scaling()
        if (event.width, event.height) != (self.px(self._current_width), self.px(self._current_height)):
            self._current_width, self._current_height = event.width / scale, event.height / scale
            self._draw()

    def _set_scaling(self, *args, **kwargs):
        super()._set_scaling(*args, **kwargs)
        self._draw()

    def cget(self, attribute_name: str):
        # Asked by child widgets, which take over the background they sit on
        return self._bg_color if attribute_name == "fg_color" else super().cget(attribute_name)

    def resize(self, width: float | None = None, height: float | None = None):
        """Ask for a new size, only when it differs."""
        if width is not None and abs(width - self._desired_width) > 0.4:
            self._set_dimensions(width=width)
        if height is not None and abs(height - self._desired_height) > 0.4:
            self._set_dimensions(height=height)

    def _on_focus(self, focused: bool):
        self._focused = focused
        self._draw()

    @property
    def ring(self) -> bool:
        """Show the focus ring: the widget has the focus and the keyboard is in use."""
        return self._focused and _store(self, "input").get("keyboard", True)

    def focus_set(self):
        self.canvas.focus_set()


class Text(Drawn):
    """Text that wraps to the width it is given and takes the height it needs."""

    def __init__(self, parent, text: str = "", role: str = "body", color=COLOR_TEXT, width: float | None = None,
                 icon: str | None = None, dot=None):
        self._text, self._role, self._color, self._fixed = text, role, color, width
        self._icon, self._dot = icon, dot
        super().__init__(parent, width=width or 20, height=TYPE[role][1])
        self._fit()
        self._draw()

    def _lead(self) -> int:
        return self.px(24) if self._icon else self.px(14) if self._dot else 0

    def _fit(self):
        """Natural width for a text that is not told its width."""
        if self._fixed is None:
            widest = max((self.measure(line, self._role) for line in self._text.split("\n")), default=0)
            self.resize(width=(widest + self._lead()) / self._get_widget_scaling() + 2)

    def _set_scaling(self, *args, **kwargs):
        super()._set_scaling(*args, **kwargs)
        self._fit()  # fonts do not grow exactly with the scaling

    def paint(self, width: int, height: int):
        lead, step = self._lead(), self.px(TYPE[self._role][1])
        lines = wrap(lambda t: self.measure(t, self._role), self._text, max(20, width - lead + 1)) if self._text else []
        for i, line in enumerate(lines):
            self.draw_text(lead, step * (i + 0.5), line, self._role, self._color)
        if self._icon:
            self.draw_icon(self.px(8), step / 2, self._icon, self._color)
        if self._dot:
            self.draw_dot(self.px(4), step / 2, self._dot)
        self.resize(height=TYPE[self._role][1] * max(1, len(lines)))

    def configure(self, require_redraw=False, **kw):
        changed = False
        for option, name in (("text", "_text"), ("text_color", "_color"), ("icon", "_icon"), ("dot", "_dot")):
            if option in kw:
                value = kw.pop(option)
                changed |= getattr(self, name) != value
                setattr(self, name, value)
        if kw or require_redraw:
            super().configure(require_redraw, **kw)
        if changed:
            self._fit()
            self._draw()

    def cget(self, name: str):
        return self._text if name == "text" else super().cget(name)


class Button(Drawn):
    """
    kind: "primary" | "outline" | "ghost" (no border) | "icon" (bordered square) | "bare" (icon only)
    """

    def __init__(self, parent, text: str = "", command=None, kind: str = "outline", icon: str | None = None,
                 icon_after: str | None = None, tip: str = "", height: int = CONTROL_HEIGHT, width: float | None = None,
                 icon_color=None, enabled: bool = True, dot=None):
        self._text, self._command, self._kind, self._dot = text, command, kind, dot
        self._icon, self._icon_after, self._icon_color = icon, icon_after, icon_color
        self._tip, self._fixed, self._enabled = tip, width, enabled
        self._hover = self._pressed = False
        size = 30 if kind in ("icon", "bare") else height
        super().__init__(parent, width=width or size, height=size, focusable=True)
        self._fit()
        bind = self.canvas.bind
        bind("<Enter>", self._on_enter)
        bind("<Leave>", self._on_leave)
        bind("<ButtonPress-1>", self._on_press)
        bind("<ButtonRelease-1>", self._on_release)
        bind("<space>", lambda _e: self.invoke())
        bind("<Return>", lambda _e: self.invoke())
        self._draw()

    def _role(self) -> str:
        return "strong" if self._kind == "primary" else "body"

    def _content_width(self) -> int:
        width = self.measure(self._text, self._role()) if self._text else 0
        for name in (self._icon, self._icon_after):
            if name:
                width += self.px(16) + (self.px(8) if self._text else 0)
        return width + (self.px(14) if self._dot else 0)

    def _fit(self):
        if self._fixed is None and self._kind not in ("icon", "bare"):
            self.resize(width=self._content_width() / self._get_widget_scaling() + (16 if self._kind == "ghost" else 28))

    def set(self, **options):
        """Change text, enabled, icon, icon_after, dot, kind, tip or command."""
        changed = False
        for name, value in options.items():
            changed |= getattr(self, f"_{name}") != value
            setattr(self, f"_{name}", value)
        if changed:
            self.canvas.configure(takefocus=self._enabled)
            self._fit()
            self._draw()

    def _colors(self):
        """Fill, border and content colour for the current state."""
        if self._kind == "primary":
            if not self._enabled:
                return COLOR_DISABLED_FILL, None, COLOR_DISABLED
            return COLOR_PRIMARY_HOVER if self._hover else COLOR_PRIMARY, None, COLOR_ON_PRIMARY
        content = COLOR_TEXT if self._enabled else COLOR_DISABLED
        hover = COLOR_SELECTED if self._pressed else COLOR_HOVER
        if self._kind in ("ghost", "bare"):
            return (hover if self._hover and self._enabled else None), None, content
        return (hover if self._hover and self._enabled else COLOR_PANEL), COLOR_BORDER, content

    def paint(self, width: int, height: int):
        fill, border, content = self._colors()
        if self.ring:
            self.draw_box(0, 0, width, height, RADIUS_CONTROL + 1, border=COLOR_ACCENT, line=2)
            inset = self.px(3)
            if fill:
                self.draw_box(inset, inset, width - 2 * inset, height - 2 * inset, RADIUS_CONTROL - 2, fill=fill)
        elif fill or border:
            self.draw_box(0, 0, width, height, RADIUS_CONTROL, fill=fill, border=border)
        middle, step = height / 2, self.px(16)
        x = (width - self._content_width()) / 2
        if self._dot:
            self.draw_dot(x + self.px(4), middle, self._dot)
            x += self.px(14)
        if self._icon:
            self.draw_icon(x + step / 2, middle, self._icon, self._icon_color if self._icon_color and self._enabled else content)
            x += step + self.px(8)
        if self._text:
            self.draw_text(x, middle, self._text, self._role(), content)
            x += self.measure(self._text, self._role()) + self.px(8)
        if self._icon_after:
            self.draw_icon(x + step / 2, middle, self._icon_after, content)

    def invoke(self):
        if self._enabled and self._command:
            self._command()
        return "break"

    def _on_focus(self, focused: bool):
        super()._on_focus(focused)
        if self._tip and not focused:
            self.tooltip.hide()

    def _on_enter(self, event):
        self._hover = True
        self.canvas.configure(cursor="hand2" if self._enabled else "")
        self._draw()
        if self._tip:
            self.tooltip.show(self._tip, self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 4)

    def _on_leave(self, _event):
        self._hover = self._pressed = False
        self.tooltip.hide()
        self._draw()

    def _on_press(self, _event):
        self._pressed = True
        self.tooltip.hide()
        self.canvas.focus_set()  # so that a field being edited is finished first
        self._draw()

    def _on_release(self, event):
        pressed, self._pressed = self._pressed, False
        self._draw()
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()


class Dropdown(Button):
    """Button that shows the current choice and opens a menu of the others."""

    def __init__(self, parent, values: list[str], command, icon: str | None = "funnel", prefix: str = "",
                 kind: str = "outline", width: float | None = None, tip: str = ""):
        self.value, self._values, self._on_choose, self._prefix = values[0], values, command, prefix
        super().__init__(parent, prefix + values[0], self.open, kind, icon, "chevron-down", tip, width=width)
        self.canvas.bind("<Down>", lambda _e: self.open())

    def open(self):
        popup_menu(self, [(v, lambda v=v: self.choose(v)) for v in self._values], self.value)

    def choose(self, value: str):
        self.value = value
        self.set(text=self._prefix + value)
        self._on_choose(value)


class NavItem(Drawn):
    """Row of the sidebar."""

    def __init__(self, parent, text: str, icon: str | None, command, dot=None):
        self.text, self._icon, self._command, self._dot = text, icon, command, dot
        self._selected = self._hover = self._compact = False
        self._count = 0
        self._text_color = COLOR_TEXT
        super().__init__(parent, width=60, height=32, focusable=True)
        bind = self.canvas.bind
        bind("<Enter>", lambda _e: self._set_hover(True))
        bind("<Leave>", lambda _e: self._set_hover(False))
        bind("<ButtonRelease-1>", lambda _e: self.invoke())
        bind("<space>", lambda _e: self.invoke())
        bind("<Return>", lambda _e: self.invoke())
        bind("<Down>", lambda e: e.widget.tk_focusNext().focus_set())
        bind("<Up>", lambda e: e.widget.tk_focusPrev().focus_set())
        self.canvas.configure(cursor="hand2")
        self._draw()

    def invoke(self):
        self.tooltip.hide()
        self.canvas.focus_set()
        self._command()

    def _set_hover(self, on: bool):
        self._hover = on
        self._draw()
        if on and (self._compact or self._cut):
            self.tooltip.show(self.text, self.winfo_rootx() + self.winfo_width() + 4, self.winfo_rooty() + 4)
        else:
            self.tooltip.hide()

    def set(self, **options):
        """Change text, selected, compact, count, icon, dot or text_color."""
        changed = False
        for name, value in options.items():
            name = "text" if name == "text" else f"_{name}"
            changed |= getattr(self, name) != value
            setattr(self, name, value)
        if changed:
            self._draw()

    def paint(self, width: int, height: int):
        fill = COLOR_SELECTED if self._selected else COLOR_HOVER if self._hover else None
        if fill or self.ring:
            self.draw_box(0, 0, width, height, RADIUS_NAV, fill=fill, border=COLOR_ACCENT if self.ring else None, line=2)
        middle = height / 2
        x = width / 2 if self._compact else self.px(12 + 8)
        if self._icon:
            self.draw_icon(x, middle, self._icon)
        elif self._dot:
            self.draw_dot(x if self._compact else x - self.px(1), middle, self._dot)
        self._cut = False
        if self._compact:
            if self._count:
                self.draw_dot(width - self.px(9), self.px(9), COLOR_REVIEW_DOT, 7)
            return
        end = width - self.px(8)
        if self._count:
            text = str(self._count) if self._count < 1000 else "999+"
            badge = max(self.px(20), self.measure(text, "hint") + self.px(10))
            self.draw_box(end - badge, round(middle - self.px(9)), badge, self.px(18), 5,
                          fill=COLOR_PANEL if self._selected else COLOR_SELECTED)
            self.draw_text(end - badge / 2, middle, text, "hint", anchor="center")
            end -= badge + self.px(3)
        x = self.px(12 + 16 + 8)
        text = self.text
        while text and self.measure(text, "body") > end - x:
            text, self._cut = text.rstrip("…")[:-1].rstrip() + "…", True
            if text == "…":
                break
        self.draw_text(x, middle, text, "body", self._text_color)

    _cut = False


class SectionToggle(Drawn):
    """Heading of a sidebar group, which folds and unfolds it."""

    def __init__(self, parent, text: str, command):
        self._text, self._command, self.open = text, command, True
        super().__init__(parent, width=60, height=24, focusable=True)
        for sequence in ("<ButtonRelease-1>", "<space>", "<Return>"):
            self.canvas.bind(sequence, lambda _e: self.toggle())
        self.canvas.configure(cursor="hand2")
        self._draw()

    def toggle(self):
        self.open = not self.open
        self._draw()
        self._command(self.open)

    def paint(self, width: int, height: int):
        if self.ring:
            self.draw_box(0, 0, width, height, RADIUS_NAV, border=COLOR_ACCENT, line=2)
        x = self.px(12)
        self.draw_text(x, height / 2, self._text, "label", COLOR_TEXT_MUTED)
        self.draw_icon(x + self.measure(self._text, "label") + self.px(14), height / 2,
                       "chevron-down" if self.open else "chevron-right", COLOR_TEXT_MUTED, 14)


class Choices(Drawn):
    """One choice out of a few, drawn as tabs or as radio buttons. Arrow keys change it."""

    def __init__(self, parent, values: list[str], command, style: str = "tabs", variable=None, tips: dict | None = None):
        self._values, self._command, self._style, self._tips = values, command, style, tips or {}
        self._variable = variable or tk.StringVar(parent, value=values[0])
        self._areas: list[tuple[int, int, str]] = []
        self._over = None
        super().__init__(parent, width=100, height=40 if style == "tabs" else 24, focusable=True)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda _e: self._on_motion(None))
        self.canvas.bind("<ButtonRelease-1>", self._on_click)
        self.canvas.bind("<Left>", lambda _e: self._step(-1))
        self.canvas.bind("<Right>", lambda _e: self._step(1))
        self._variable.trace_add("write", lambda *_: self.winfo_exists() and self._draw())
        self._draw()
        self.resize(width=(self._areas[-1][1] / self._get_widget_scaling()) + 2)

    def get(self) -> str:
        return self._variable.get()

    def choose(self, value: str):
        self._variable.set(value)
        self._command(value)

    def _step(self, by: int):
        at = self._values.index(self.get()) + by
        if 0 <= at < len(self._values):
            self.choose(self._values[at])

    def _at(self, event) -> str | None:
        return next((v for x0, x1, v in self._areas if event and x0 <= event.x <= x1), None)

    def _on_motion(self, event):
        over = self._at(event)
        if over != self._over:
            self._over = over
            self.canvas.configure(cursor="hand2" if over else "")
            self._draw()
            self.tooltip.show(self._tips.get(over, ""), event.x_root if event else 0,
                              self.winfo_rooty() + self.winfo_height() + 4)

    def _on_click(self, event):
        self.canvas.focus_set()
        if value := self._at(event):
            self.choose(value)

    def paint(self, width: int, height: int):
        self._areas = []
        tabs = self._style == "tabs"
        x = 0
        if tabs:
            self.canvas.create_rectangle(0, height - self.px(1), width, height, width=0, fill=self.color(COLOR_BORDER))
        for value in self._values:
            on = value == self.get()
            if tabs:
                role = "strong" if on else "body"
                size = max(self.measure(value, "strong"), self.measure(value, "body")) + self.px(12)
                color = COLOR_ACCENT if on else COLOR_TEXT if self._over == value else COLOR_TEXT_SOFT
                if on and self.ring:
                    self.draw_box(x, self.px(5), size, height - self.px(12), RADIUS_ROW, border=COLOR_ACCENT, line=2)
                self.draw_text(x + size / 2, height / 2 - self.px(1), value, role, COLOR_TEXT if on else color, "center")
                if on:
                    self.canvas.create_rectangle(x, height - self.px(2), x + size, height, width=0, fill=self.color(COLOR_ACCENT))
                self._areas.append((x, x + size, value))
                x += size + self.px(20)
            else:
                ring, middle = self.px(16), height / 2
                size = ring + self.px(8) + self.measure(value, "body")
                top = round(middle - ring / 2)
                if on and self.ring:
                    self.draw_box(x, 0, size + self.px(12), height, RADIUS_ROW, border=COLOR_ACCENT, line=2)
                left = x + self.px(5)
                self.draw_box(left, top, ring, ring, 8, border=COLOR_ACCENT if on else COLOR_DISABLED)
                if on:
                    self.draw_dot(left + ring / 2, top + ring / 2, COLOR_ACCENT, 8)
                self.draw_text(left + ring + self.px(8), middle, value)
                self._areas.append((x, x + size + self.px(10), value))
                x += size + self.px(38)


def _draw_switch(on: bool, track: str, thumb: str, pixels: float) -> Image.Image:
    k = 6
    width, height = round(34 * pixels), round(18 * pixels)
    image = Image.new("RGBA", (width * k, height * k), track + "00")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width * k - 1, height * k - 1), height * k / 2, fill=track)
    size, gap = 14 * pixels * k, 2 * pixels * k
    left = width * k - gap - size if on else gap
    draw.ellipse((left, gap, left + size, gap + size), fill=thumb)
    return image.resize((width, height), Image.BOX)


class Switch(Drawn):
    """On/off switch."""

    def __init__(self, parent, on: bool = False, command=None, tip: str = ""):
        self._on, self._command = on, command
        super().__init__(parent, width=42, height=26, focusable=True)
        for sequence in ("<ButtonRelease-1>", "<space>", "<Return>"):
            self.canvas.bind(sequence, lambda _e: (self.canvas.focus_set(), self.toggle()) and "break")
        self.canvas.configure(cursor="hand2")
        self._draw()

    def get(self) -> bool:
        return self._on

    def toggle(self):
        self._on = not self._on
        self._draw()
        if self._command:
            self._command(self._on)

    def paint(self, width: int, height: int):
        if self.ring:
            self.draw_box(0, 0, width, height, 13, border=COLOR_ACCENT, line=2)
        draw_switch(self, self.px(4), self.px(4), self._on)


def draw_switch(widget: Drawn, x: int, y: int, on: bool):
    track, thumb = widget.color(COLOR_PRIMARY if on else COLOR_DISABLED), widget.color(COLOR_ON_PRIMARY)
    scale = widget._get_widget_scaling()
    widget.canvas.create_image(x, y, anchor="nw", image=widget.image(
        ("switch", on, track, round(scale * 100)), lambda: _draw_switch(on, track, thumb, scale)))


class Logo(Drawn):
    def __init__(self, parent, size: int = 22):
        self._size = size
        super().__init__(parent, width=size, height=size)
        self._draw()

    def paint(self, width: int, height: int):
        self.draw_box(0, 0, width, height, round(5 * self._size / 22), fill=COLOR_LOGO)
        self.canvas.create_text(width / 2, height / 2, text="S", fill=self.color(COLOR_LOGO_LETTER),
                                font=(_family(self, "bold")[0], -round(height * 0.64), "bold"))


# -------------------------------------------------------------------
# Layout and text fields
# -------------------------------------------------------------------

def row(parent, **kw) -> ctk.CTkFrame:
    """Invisible container."""
    kw = {"width": 0, "height": 0, **kw}
    return ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0, **kw)


class Panel(Drawn):
    """
    Bordered, rounded frame for other widgets. CTkFrame rounds its size down to even pixels, which
    would leave out the right or bottom border of a frame that is filled up to its edge.
    """

    def __init__(self, parent, color=COLOR_PANEL, radius: int = RADIUS_PANEL):
        self._fill, self._radius = color, radius
        super().__init__(parent, width=0, height=0)
        self._draw()

    def paint(self, width: int, height: int):
        self.draw_box(0, 0, width, height, self._radius, fill=self._fill, border=COLOR_BORDER)

    def cget(self, attribute_name: str):
        return self._fill if attribute_name == "fg_color" else super().cget(attribute_name)


def panel(parent, **kw) -> Panel:
    return Panel(parent, **kw)


def line(parent, color=COLOR_DIVIDER, vertical: bool = False) -> ctk.CTkFrame:
    size = {"width": 1, "height": 10} if vertical else {"height": 1, "width": 10}
    return ctk.CTkFrame(parent, corner_radius=0, fg_color=color, bg_color=color, **size)


def field(parent, icon: str | None = None, **kw) -> tuple[ctk.CTkFrame, ctk.CTkEntry]:
    """Text box, optionally with an icon inside it. Lay out the frame; read the entry."""
    frame = ctk.CTkFrame(parent, fg_color=COLOR_PANEL, border_color=COLOR_BORDER, border_width=1,
                         corner_radius=RADIUS_CONTROL, width=0, height=CONTROL_HEIGHT)
    frame.grid_columnconfigure(1, weight=1)
    if icon:
        Icon(frame, icon, COLOR_TEXT_SOFT).grid(row=0, column=0, padx=(10, 0))
    entry = ctk.CTkEntry(frame, height=CONTROL_HEIGHT - 6, width=40, border_width=0, corner_radius=0, fg_color=COLOR_PANEL,
                         text_color=COLOR_TEXT, placeholder_text_color=COLOR_TEXT_MUTED,
                         font=ctk_font(parent, "body"), **kw)
    entry.grid(row=0, column=1, sticky="ew", padx=(6 if icon else 10, 10), pady=3)
    entry.bind("<FocusIn>", lambda _e: frame.configure(border_color=COLOR_ACCENT, border_width=2), add="+")
    entry.bind("<FocusOut>", lambda _e: frame.configure(border_color=COLOR_BORDER, border_width=1), add="+")
    return frame, entry


def set_field_enabled(frame: ctk.CTkFrame, entry: ctk.CTkEntry, enabled: bool):
    fill = COLOR_PANEL if enabled else COLOR_DISABLED_FILL
    frame.configure(fg_color=fill)
    entry.configure(state="normal" if enabled else "disabled", fg_color=fill, bg_color=fill,
                    text_color=COLOR_TEXT if enabled else COLOR_DISABLED)


class Icon(Drawn):
    def __init__(self, parent, name: str, color=COLOR_TEXT, size: int = 16):
        self._icon_name, self._color, self._size = name, color, size
        super().__init__(parent, width=size, height=size)
        self._draw()

    def set(self, name: str):
        self._icon_name = name
        self._draw()

    def paint(self, width: int, height: int):
        self.draw_icon(width / 2, height / 2, self._icon_name, self._color, self._size)


class Scrollbar(Drawn):
    """Thin scrollbar that is only there when there is something to scroll."""

    WIDTH = 12

    def __init__(self, parent, command):
        self._command, self._first, self._last = command, 0.0, 1.0
        self._grab = None  # where the thumb was taken
        self._over = self._shown = False
        self._job = None
        super().__init__(parent, width=self.WIDTH, height=20)
        self.canvas.bind("<Enter>", lambda _e: self._point(True))
        self.canvas.bind("<Leave>", lambda _e: self._point(False))
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    @property
    def needed(self) -> bool:
        return self._first > 0.0005 or self._last < 0.9995

    def set(self, first: float, last: float):
        if (first, last) != (self._first, self._last):
            self._first, self._last = first, last
            self._draw()

    def keep_shown(self, show, hide):
        """
        Call *show* or *hide* when that has to change. Once Tk is idle: a widget that is taken away
        while its parent is being laid out is put back by Tk.
        """
        if self._job is None and self.needed != self._shown:
            def change():
                self._job = None
                if self.needed != self._shown:
                    self._shown = self.needed
                    (show if self._shown else hide)()
            self._job = self.after_idle(change)

    def _thumb(self) -> tuple[int, int]:
        """Top and bottom of the thumb. It never gets too small to take."""
        height = self.px(self._current_height)
        size = min(height, max(self.px(28), round((self._last - self._first) * height)))
        span = 1 - (self._last - self._first)
        top = round((height - size) * (self._first / span if span > 0 else 0))
        return top, top + size

    def paint(self, width: int, height: int):
        if self.needed:
            top, bottom = self._thumb()
            self.draw_box(self.px(3), top + self.px(3), width - self.px(6), bottom - top - self.px(6), 3,
                          fill=COLOR_DISABLED if self._over or self._grab is not None else COLOR_BORDER)

    def _point(self, over: bool):
        self._over = over
        self._draw()

    def _on_press(self, event):
        top, bottom = self._thumb()
        if top <= event.y <= bottom:
            self._grab = event.y - top
        else:
            self._grab = (bottom - top) / 2
            self._on_drag(event)

    def _on_drag(self, event):
        top, bottom = self._thumb()
        room = self.px(self._current_height) - (bottom - top)
        if self._grab is not None and room > 0:
            at = max(0.0, min(1.0, (event.y - self._grab) / room))
            self._command("moveto", at * (1 - (self._last - self._first)))

    def _on_release(self, _event):
        self._grab = None
        self._draw()


class ScrollArea(ctk.CTkFrame):
    """
    Content that scrolls when it does not fit. Put widgets into ``inner``.
    It asks for the height of its content, so in a stretching grid row it is only as tall as needed.
    """

    def __init__(self, parent, color=COLOR_BG):
        super().__init__(parent, fg_color=color, corner_radius=0, width=0, height=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        # Wider than one pixel: Tk does not lay a grid out again that asks for one pixel or less
        self._area = tk.Canvas(self, highlightthickness=0, bd=0, width=10, height=10,
                               bg=self._apply_appearance_mode(color))
        self._area.grid(row=0, column=0, sticky="nsew")
        self._bar = Scrollbar(self, self._scroll_command)
        self._space = 0  # beside the content, for the scrollbar
        self.inner = ctk.CTkFrame(self._area, fg_color=color, bg_color=color, corner_radius=0, width=0, height=0)
        self._item = self._area.create_window(0, 0, anchor="nw", window=self.inner)
        self._area.configure(yscrollcommand=self._on_view)
        self._area.bind("<Configure>", self._fit)
        self.inner.bind("<Configure>", self._fit)

    def _fit(self, _event=None):
        if not self.winfo_exists():
            return
        self._size_bar()
        need, width = self.inner.winfo_reqheight(), self._area.winfo_width()
        self._area.itemconfigure(self._item, width=width)
        self._area.configure(scrollregion=(0, 0, width, max(self._area.winfo_height(), need)))
        if self._area.winfo_reqheight() != min(need, 8000):
            self._area.configure(height=min(need, 8000))

    def _set_appearance_mode(self, mode_string):
        super()._set_appearance_mode(mode_string)
        if hasattr(self, "_area"):
            self._area.configure(bg=self._apply_appearance_mode(self.cget("fg_color")))

    def _on_view(self, first, last):
        self._bar.set(float(first), float(last))
        self._bar.keep_shown(self._show_bar, self._hide_bar)

    def _show_bar(self):
        self._bar.place(relx=1, y=0, anchor="ne")
        self._size_bar()

    def _hide_bar(self):
        self._bar.place_forget()
        self._size_bar()

    def _size_bar(self):
        self._bar.resize(height=self._area.winfo_height() / self._get_widget_scaling())
        space = self._bar.px(self._bar.WIDTH) if self._bar.needed and self._bar.winfo_manager() else 0
        if space != self._space:
            self._space = space
            self._area.grid_configure(padx=(0, space))

    def _scroll_command(self, *args):
        self._area.yview(*args)

    def scroll_by(self, steps: float) -> bool:
        first, last = self._area.yview()
        if (steps < 0 and first <= 0) or (steps > 0 and last >= 1):
            return False
        total = self._area.bbox(self._item)[3]
        self._area.yview_moveto(first + steps * 60 * self._get_widget_scaling() / max(1, total))
        return True

    def reveal(self, widget):
        top = widget.winfo_rooty() - self._area.winfo_rooty()
        bottom, view = top + widget.winfo_height(), self._area.winfo_height()
        by = top - 12 if top < 0 else min(bottom + 12 - view, top) if bottom > view else 0
        if by:
            self._area.yview_moveto(self._area.yview()[0] + by / max(1, self._area.bbox(self._item)[3]))

    def clear(self):
        for widget in self.inner.winfo_children():
            widget.destroy()
