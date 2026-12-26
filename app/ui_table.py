"""
Table for lists of files, rules and events.

Only the rows in view are drawn, on one canvas, so long lists stay fast. Rows grow when a name or
path needs more lines. The arrow keys move between rows and their actions; Enter activates.
"""

from dataclasses import dataclass, field
from typing import Callable


from app import ui_kit as ui


@dataclass
class Action:
    """Something to click in a cell: a bordered icon, a labelled button or a switch."""
    command: Callable[[], None]
    icon: str | None = None
    text: str = ""
    tip: str = ""
    color: tuple | None = None
    active: tuple | None = None   # colour of the state this action has set
    enabled: bool = True
    switch: bool | None = None
    border: bool = True


@dataclass
class Cell:
    text: str = ""
    sub: str = ""
    icon: str | None = None
    icon_size: int = 18
    dot: tuple | None = None
    strong: bool = False
    color: tuple = ui.COLOR_TEXT
    sub_color: tuple = ui.COLOR_TEXT_SOFT
    sub_icon: str | None = None
    actions: list[Action] = field(default_factory=list)
    tip: str = ""


@dataclass
class Column:
    title: str = ""
    width: int = 100
    weight: int = 0
    align: str = "left"
    role: str = "body"


@dataclass
class Row:
    key: object
    cells: list[Cell]


@dataclass
class _Laid:
    top: int
    height: int
    lines: list  # per cell: (text lines, sub lines)


class Table(ui.Drawn):
    """
    columns     widths in logical pixels; the space left over goes to columns with a weight
    on_select   makes rows selectable; called with the key of the chosen row
    on_open     called with the key on double click or Enter
    max_height  asks for no more height than this; None asks for all of it
    """

    def __init__(self, parent, columns: list[Column], row_height: int = 44, header: int = 34, header_fill: bool = True,
                 on_select=None, on_open=None, dividers: bool = False, inset: int = 16, margin: int = 4,
                 outline_selected: bool = False, max_height: int | None = None, bottom: int = 4,
                 round_top: bool = False, round_bottom: bool = False):
        self._columns, self._row_height, self._header, self._header_fill = columns, row_height, header, header_fill
        self._on_select, self._on_open, self._dividers = on_select, on_open, dividers
        self._inset, self._margin, self._outline, self._max, self._bottom = inset, margin, outline_selected, max_height, bottom
        self._round = round_top, round_bottom  # corners of the panel around the table
        self.rows: list[Row] = []
        self._laid: list[_Laid] = []
        self._laid_for = None
        self._total = self._top = 0
        self.selected = None
        self._hover = self._cursor = -1
        self._hover_action = self._cursor_action = -1
        self._hits: list[tuple] = []  # (x0, y0, x1, y1, row, action index, action)
        self.on_scroll = None
        super().__init__(parent, width=100, height=header + row_height, focusable=True)
        self._bar = ui.Scrollbar(self, self._scroll_command)
        bind = self.canvas.bind
        bind("<Motion>", self._on_motion)
        bind("<Leave>", lambda _e: self._point(-1, -1))
        bind("<ButtonRelease-1>", self._on_click)
        bind("<Double-Button-1>", self._on_double)
        for sequence, by in (("<Up>", -1), ("<Down>", 1), ("<Prior>", -8), ("<Next>", 8), ("<Home>", -10**6), ("<End>", 10**6)):
            bind(sequence, lambda _e, by=by: self._move(by))
        bind("<Left>", lambda _e: self._move_action(-1))
        bind("<Right>", lambda _e: self._move_action(1))
        bind("<Return>", lambda _e: self._activate())
        bind("<space>", lambda _e: self._activate())
        self._draw()

    # -- content -----------------------------------------------------------------
    def set_rows(self, rows: list[Row], selected=None):
        """Show *rows*. The view stays on the row it was on, also when newer ones arrive above it."""
        anchor = None
        if self._top > 0 and self._laid and self._laid_for:
            at = next((i for i, r in enumerate(self._laid) if r.top + r.height > self._top), None)
            if at is not None and at < len(self.rows):
                anchor = (self.rows[at].key, self._top - self._laid[at].top)
        cursor = self.rows[self._cursor].key if 0 <= self._cursor < len(self.rows) else None
        self.rows, self._laid_for = rows, None
        keys = [r.key for r in rows]
        self.selected = selected if selected in keys else None
        self._cursor = keys.index(cursor) if cursor in keys else -1
        self._hover = self._hover_action = -1
        self._lay_out()
        if anchor and anchor[0] in keys:
            self._top = self._laid[keys.index(anchor[0])].top + anchor[1]
        self._draw()

    def select(self, key):
        self.selected = key
        self._draw()

    def set_max_height(self, height: int | None):
        if height != self._max:
            self._max = height
            self._ask_height()

    def set_round(self, top: bool, bottom: bool):
        self._round = top, bottom

    def activate_action(self, key, index: int):
        """Run an action as a click would."""
        row = next(r for r in self.rows if r.key == key)
        action = [a for c in row.cells for a in c.actions][index]
        if action.enabled:
            action.command()

    # -- geometry ----------------------------------------------------------------
    def _spans(self, width: int) -> list[tuple[int, int]]:
        """(x, usable width) of every column in real pixels."""
        inset = self.px(self._inset)
        free = max(0, width - 2 * inset - sum(self.px(c.width) for c in self._columns))
        weights = sum(c.weight for c in self._columns) or 1
        spans, x = [], inset
        for i, column in enumerate(self._columns):
            size = self.px(column.width) + free * column.weight // weights
            last = i == len(self._columns) - 1
            spans.append((x, size - (0 if last else self.px(12))))
            x += size
        return spans

    def _lead(self, cell: Cell) -> int:
        return self.px(cell.icon_size + 12) if cell.icon else self.px(16) if cell.dot else 0

    def _lay_out(self):
        width = self.px(self._current_width)
        scale = self._get_widget_scaling()
        if self._laid_for == (width, scale):
            return
        self._laid_for = (width, scale)
        self._laid, top = [], 0
        spans = self._spans(width)
        for row in self.rows:
            lines, need = [], self._row_height
            for cell, column, (_, room) in zip(row.cells, self._columns, spans):
                room = max(self.px(24), room - self._lead(cell))
                role = "strong" if cell.strong else column.role
                text = ui.wrap(lambda t: self.measure(t, role), cell.text, room, 3) if cell.text else []
                sub_room = room - (self.px(20) if cell.sub_icon else 0)
                sub = ui.wrap(lambda t: self.measure(t, "hint"), cell.sub, sub_room, 3) if cell.sub else []
                lines.append((text, sub))
                need = max(need, 18 * len(text) + 16 * len(sub) + 10)
            self._laid.append(_Laid(top, self.px(need), lines))
            top += self.px(need)
        self._total = top
        self._ask_height()

    def _ask_height(self):
        height = self._header + self._total / self._get_widget_scaling() + self._bottom
        if self._max is not None:
            height = min(height, self._max)
        self.resize(height=min(height, 20000))

    def _view(self) -> int:
        return max(1, self.px(self._current_height) - self.px(self._header))

    # -- drawing -----------------------------------------------------------------
    def paint(self, width: int, height: int):
        self._hits = []
        if not hasattr(self, "_bar"):
            return
        self._lay_out()
        view = self._view()
        reach = self._total + self.px(self._bottom)
        self._top = max(0, min(self._top, reach - view))
        spans = self._spans(width)
        head = self.px(self._header)
        for i, laid in enumerate(self._laid):
            y = head + laid.top - self._top
            if y + laid.height < head or y > height:
                continue
            self._paint_row(i, laid, y, width, spans)
        if self._dividers and self.rows:
            bottom = min(height, head + reach - self._top - self.px(self._bottom))
            for x, _ in spans[1:]:
                self._line(x - self.px(13), 0, x - self.px(13), bottom)
        if head:
            self._paint_header(width, head, spans)
        if any(self._round):
            self.draw_corners(width, height, ui.RADIUS_PANEL - 1, ui.COLOR_BG, ui.COLOR_BORDER, *self._round)
        whole = max(reach, 1)
        self._show_bar(self._top / whole, min(1.0, (self._top + view) / whole))

    def _line(self, x0: int, y0: int, x1: int, y1: int, color=ui.COLOR_DIVIDER):
        size = max(1, self.px(1))
        self.canvas.create_rectangle(x0, y0, max(x1, x0 + size), max(y1, y0 + size), width=0, fill=self.color(color))

    def _paint_header(self, width: int, head: int, spans):
        fill = ui.COLOR_HOVER if self._header_fill else self._bg_color
        self.canvas.create_rectangle(0, 0, width, head, width=0, fill=self.color(fill))
        self._line(0, head - self.px(1), width, head, ui.COLOR_DIVIDER)
        for column, (x, room) in zip(self._columns, spans):
            right = column.align == "right"
            self.draw_text(x + room if right else x, head / 2, column.title, "label", ui.COLOR_TEXT_MUTED, "e" if right else "w")
        if self._dividers:
            for x, _ in spans[1:]:
                self._line(x - self.px(13), 0, x - self.px(13), head)

    def _paint_row(self, i: int, laid: _Laid, y: int, width: int, spans):
        row = self.rows[i]
        margin = self.px(self._margin)
        selected = self._on_select is not None and row.key == self.selected
        cursor = self.ring and i == self._cursor
        fill = ui.COLOR_SELECTED if selected else ui.COLOR_HOVER if i == self._hover and self._on_select else None
        ring = (cursor and self._cursor_action < 0) or (selected and self._outline and self._focused)
        if i < len(self.rows) - 1 and not selected:
            following = self.rows[i + 1].key == self.selected and self._on_select is not None
            if not following:
                self._line(margin + self.px(2), y + laid.height - self.px(1), width - margin - self.px(2), y + laid.height)
        if fill or ring:
            self.draw_box(margin, y + self.px(1), width - 2 * margin, laid.height - self.px(2), ui.RADIUS_ROW,
                          fill=fill, border=ui.COLOR_ACCENT if ring else None, line=2 if cursor and self._cursor_action < 0 else 1)
        action_index = 0
        for column, cell, (text, sub), (x, room) in zip(self._columns, row.cells, laid.lines, spans):
            middle = y + laid.height / 2
            if cell.icon:
                self.draw_icon(x + self.px(cell.icon_size) / 2, middle, cell.icon, ui.COLOR_TEXT, cell.icon_size)
            elif cell.dot:
                self.draw_dot(x + self.px(4), middle, cell.dot)
            left = x + self._lead(cell)
            role = "strong" if cell.strong else column.role
            line, small = self.px(18), self.px(16)
            top = middle - (line * len(text) + small * len(sub)) / 2
            right = column.align == "right"
            for part in text:
                self.draw_text(x + room if right else left, top + line / 2, part, role, cell.color, "e" if right else "w")
                top += line
            for n, part in enumerate(sub):
                shift = 0
                if cell.sub_icon:
                    shift = self.px(20)
                    if n == 0:
                        self.draw_icon(left + self.px(7), top + small / 2, cell.sub_icon, cell.sub_color, 14)
                self.draw_text(left + shift, top + small / 2, part, "hint", cell.sub_color)
                top += small
            if cell.actions:
                self._paint_actions(cell.actions, i, action_index, x, room, middle, right)
                action_index += len(cell.actions)

    def _action_width(self, action: Action) -> int:
        if action.switch is not None:
            return self.px(34 + 12) + self.measure(action.text, "body")
        if not action.text:
            return self.px(30)
        return self.measure(action.text, "body") + self.px(24) + (self.px(24) if action.icon else 0)

    def _paint_actions(self, actions, row: int, first: int, x: int, room: int, middle: float, right: bool):
        widths = [self._action_width(a) for a in actions]
        gap, height = self.px(6), self.px(30)
        if right:
            x += room - sum(widths) - gap * (len(actions) - 1)
        for n, (action, width) in enumerate(zip(actions, widths), start=first):
            y = round(middle - height / 2)
            hover = (row, n) == (self._hover, self._hover_action) and action.enabled
            ring = self.ring and (row, n) == (self._cursor, self._cursor_action)
            color = action.color or ui.COLOR_TEXT
            if action.switch is not None:
                if ring:
                    self.draw_box(x - self.px(4), y, width + self.px(8), height, ui.RADIUS_CONTROL, border=ui.COLOR_ACCENT, line=2)
                ui.draw_switch(self, x, round(middle - self.px(9)), action.switch)
                self.draw_text(x + self.px(34 + 12), middle, action.text)
            else:
                if action.active:
                    fill, border = ui.blend(action.active, 0.16), action.active
                else:
                    fill = ui.COLOR_HOVER if hover else ui.COLOR_PANEL if action.border else None
                    border = ui.COLOR_BORDER if action.border else None
                content = color if action.enabled else ui.COLOR_DISABLED
                if fill or border or ring:
                    self.draw_box(x, y, width, height, ui.RADIUS_CONTROL, fill=fill,
                                  border=ui.COLOR_ACCENT if ring else border, line=2 if ring else 1)
                if action.text:
                    at = x + self.px(12)
                    if action.icon:
                        self.draw_icon(at + self.px(8), middle, action.icon, content)
                        at += self.px(24)
                    self.draw_text(at, middle, action.text, color=content)
                else:
                    self.draw_icon(x + width / 2, middle, action.icon, content)
            self._hits.append((x, y, x + width, y + height, row, n, action))
            x += width + gap

    # -- scrolling ---------------------------------------------------------------
    def _show_bar(self, first: float, last: float):
        self._bar.set(first, last)
        if self._bar.needed:
            self._bar.resize(height=self._current_height - self._header - 4)
        self._bar.keep_shown(lambda: self._bar.place(relx=1, x=-1, y=self._header, anchor="ne"), self._bar.place_forget)

    def _scroll_to(self, top: int):
        self._top = max(0, min(round(top), self._total + self.px(self._bottom) - self._view()))
        self.tooltip.hide()
        self._draw()
        if self.on_scroll:
            self.on_scroll(self._top)

    def _scroll_command(self, action: str, value, *_unit):
        if action == "moveto":
            self._scroll_to(float(value) * (self._total + self.px(self._bottom)))
        else:
            self.scroll_by(float(value))

    def scroll_by(self, steps: float) -> bool:
        limit = self._total + self.px(self._bottom) - self._view()
        if limit <= 0 or (steps < 0 and self._top <= 0) or (steps > 0 and self._top >= limit):
            return False
        self._scroll_to(self._top + steps * self.px(self._row_height))
        return True

    def to_top(self):
        self._scroll_to(0)

    @property
    def scrolled(self) -> bool:
        return self._top > 0

    # -- mouse -------------------------------------------------------------------
    def _row_at(self, y: int) -> int:
        y -= self.px(self._header)
        if y < 0:
            return -1
        y += self._top
        return next((i for i, r in enumerate(self._laid) if r.top <= y < r.top + r.height), -1)

    def _hit(self, event):
        if event.y < self.px(self._header):
            return None
        return next((h for h in self._hits if h[0] <= event.x <= h[2] and h[1] <= event.y <= h[3]), None)

    def _point(self, row: int, action: int, tip: str = "", x: int = 0, y: int = 0):
        if (row, action) != (self._hover, self._hover_action):
            self._hover, self._hover_action = row, action
            self.canvas.configure(cursor="hand2" if action >= 0 or (row >= 0 and self._on_select) else "")
            self._draw()
        self.tooltip.show(tip, x, y)

    def _on_motion(self, event):
        hit, row = self._hit(event), self._row_at(event.y)
        tip = ""
        if hit:
            tip = hit[6].tip
        elif row >= 0:
            for cell, (x, room) in zip(self.rows[row].cells, self._spans(self.px(self._current_width))):
                if x <= event.x <= x + room:
                    tip = cell.tip
        self._point(row, hit[5] if hit else -1, tip, event.x_root + 12, event.y_root + 16)

    def _on_click(self, event):
        self.canvas.focus_set()
        self.tooltip.hide()
        hit, row = self._hit(event), self._row_at(event.y)
        self._cursor, self._cursor_action = row, -1
        if hit:
            if hit[6].enabled:
                hit[6].command()
        elif row >= 0:
            self._choose(row)

    def _on_double(self, event):
        row = self._row_at(event.y)
        if row >= 0 and self._on_open and not self._hit(event):
            self._on_open(self.rows[row].key)

    def _choose(self, row: int):
        if self._on_select is not None:
            key = self.rows[row].key
            self.select(key)
            self._on_select(key)

    # -- keyboard ----------------------------------------------------------------
    def _on_focus(self, focused: bool):
        if focused and self._cursor < 0 and self.rows:
            self._cursor = next((i for i, r in enumerate(self.rows) if r.key == self.selected), 0)
            self._cursor_action = -1
        super()._on_focus(focused)

    def _move(self, by: int):
        if not self.rows:
            return "break"
        self._cursor = max(0, min(len(self.rows) - 1, self._cursor + by))
        self._cursor_action = min(self._cursor_action, len(self._row_actions()) - 1)
        self._reveal(self._cursor)
        self._choose(self._cursor)
        self._draw()
        return "break"

    def _reveal(self, row: int):
        laid, view = self._laid[row], self._view()
        if laid.top < self._top:
            self._scroll_to(laid.top)
        elif laid.top + laid.height > self._top + view:
            self._scroll_to(laid.top + laid.height - view)

    def _row_actions(self) -> list[Action]:
        if not 0 <= self._cursor < len(self.rows):
            return []
        return [a for cell in self.rows[self._cursor].cells for a in cell.actions]

    def _move_action(self, by: int):
        self._cursor_action = max(-1, min(len(self._row_actions()) - 1, self._cursor_action + by))
        self._draw()
        return "break"

    def _activate(self):
        actions = self._row_actions()
        if 0 <= self._cursor_action < len(actions):
            if actions[self._cursor_action].enabled:
                actions[self._cursor_action].command()
        elif 0 <= self._cursor < len(self.rows):
            if self._on_open:
                self._on_open(self.rows[self._cursor].key)
            else:
                self._choose(self._cursor)
        return "break"


class ListPanel(ui.Panel):
    """Bordered panel around a table, with an optional heading above it and a message when it is empty."""

    def __init__(self, parent, columns: list[Column], title: str = "", hint: str = "", empty: tuple[str, str] = ("", ""), **table):
        super().__init__(parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.title = self.hint = None
        self.top = ui.row(self)
        if title:
            self.top.grid(row=0, column=0, sticky="ew", padx=16, pady=(9, 9))
            self.top.grid_columnconfigure(0, weight=1)
            self.title = ui.Text(self.top, title, "heading")
            self.title.grid(row=0, column=0, sticky="w")
            if hint:
                self.hint = ui.Text(self.top, hint, "label", ui.COLOR_TEXT_SOFT)
                self.hint.grid(row=1, column=0, sticky="w")
            ui.line(self).grid(row=1, column=0, sticky="ew", padx=1)
        self.table = Table(self, columns, round_top=not title, round_bottom=True, **table)
        self.table.grid(row=2, column=0, sticky="nsew", padx=1, pady=(0 if title else 1, 1))
        self._empty = ui.row(self)
        self._empty.grid_columnconfigure(0, weight=1)
        self._empty_title = ui.Text(self._empty, empty[0], "strong")
        self._empty_title.grid(row=0, column=0, sticky="ew")
        self._empty_text = ui.Text(self._empty, empty[1], "label", ui.COLOR_TEXT_SOFT)
        self._empty_text.grid(row=1, column=0, sticky="ew", pady=(2, 0))

    def set_rows(self, rows: list[Row], selected=None, empty: tuple[str, str] | None = None):
        if empty:
            self._empty_title.configure(text=empty[0])
            self._empty_text.configure(text=empty[1])
        self.table.set_round(not self.title, bool(rows))
        if rows:
            self._empty.grid_forget()
        else:
            self._empty.grid(row=3, column=0, sticky="ew", padx=16, pady=(12, 16))
        self.table.set_rows(rows, selected)
