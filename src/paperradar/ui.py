import webbrowser
from datetime import datetime
from typing import get_args

from rich.table import Table
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Input, OptionList, Select, Static

from .core import Kind, Status, load, save, select
from .dialogs import Add, Manager


class Editor(ModalScreen):
    AUTO_FOCUS = "#alias"
    BINDINGS = [("escape", "dismiss", "取消"), ("ctrl+s", "save", "保存")]

    def action_save(self):
        self.query_one(Button).press()

    def __init__(self, row):
        super().__init__()
        self.row = row

    def compose(self):
        p = self.row.personal
        with VerticalScroll(id="dialog"):
            v = self.row.venue
            label = (
                "专刊短标题"
                if v.kind == "si"
                else "会议缩写（自动附加年份）"
                if v.edition
                else "期刊缩写"
                if v.kind in ("journal", "watchlist")
                else "显示名称"
            )
            yield Static(v.title, markup=False, id="full_title")
            yield Static(label + "  ·  留空恢复原名")
            yield Input(value=self.row.alias, placeholder="输入简称", id="alias")
            yield Select(
                [(s, s) for s in get_args(Status)],
                value=p.status,
                allow_blank=False,
                id="status",
            )
            yield Input(
                value=str(p.goal or ""),
                placeholder="个人目标日期 YYYY-MM-DD，留空清除",
                id="goal",
            )
            yield Input(value=p.note, placeholder="个人备注", id="note")
            yield Button("保存", variant="primary")
            yield Static("Ctrl+S 保存 · Esc 取消", id="error", markup=False)

    def on_button_pressed(self):
        try:
            p = save(
                self.row.track.id,
                venue=self.row.venue,
                alias=self.query_one("#alias", Input).value,
                status=self.query_one(Select).value,
                goal=self.query_one("#goal", Input).value or None,
                note=self.query_one("#note", Input).value,
            )
        except (ValueError, OSError) as exc:
            self.query_one("#error", Static).update(str(exc))
            return
        self.dismiss(p)


class Radar(App):
    TITLE = "PaperRadar"
    CSS = """
    Screen {background: #0e1726;}
    Header, Footer {background: #142740;}
    #summary {height: 2; padding: 0 1; color: #63e8d3; text-style: bold;}
    #query {height: 3;}
    #main {height: 1fr;}
    #items {width: 55%; border: round #355779; background: #101d30;}
    #items:focus {border: round #63e8d3;}
    #items > .option-list--option-highlighted {background: #204667; color: white;}
    #right {width: 45%; border: round #355779; padding: 0 1;}
    #detail {height: auto;}
    .compact #main {layout: vertical;}
    .compact #items, .compact #right {width: 100%; height: 1fr;}
    Editor {align: center middle; background: #060b15 65%;}
    #dialog {width: 90%; max-width: 65; height: 24; max-height: 96%; border: round #63e8d3; padding: 1 2; background: #142740;}
    #full_title {max-height: 3; color: #63e8d3;}
    #error {color: #ffbb80;}
    """
    BINDINGS = [
        ("slash", "search", "搜索"),
        ("f", "filter", "类型"),
        ("a", "add", "添加"),
        ("u", "subscriptions", "订阅"),
        ("i", "inbox", "审核"),
        ("s", "star", "收藏"),
        ("b", "bookmarks", "只看收藏"),
        ("h", "all", "历史"),
        ("e", "edit", "编辑"),
        ("o", "open", "官网"),
        ("q", "quit", "退出"),
        ("escape", "clear", "清除"),
        ("j", "down", "下移"),
        ("k", "up", "上移"),
    ]

    def __init__(self, rows):
        super().__init__()
        self.rows = rows
        self.visible_rows = []
        self.kinds = [None, *get_args(Kind)]
        self.kind_index = 0
        self.starred = False
        self.history = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(id="summary")
        yield Input(
            placeholder="/ 搜索标题、标签或备注  ·  Enter 返回列表  ·  Esc 清除",
            id="query",
        )
        with Horizontal(id="main"):
            yield OptionList(id="items")
            with VerticalScroll(id="right"):
                yield Static(id="detail", markup=False)
        yield Footer()

    def on_resize(self, event):
        self.screen_stack[0].set_class(event.size.width < 85, "compact")

    def on_mount(self):
        self.items = self.query_one(OptionList)
        self.items.focus()
        self.rebuild()
        self.set_interval(30, self.tick)

    def tick(self):
        if len(self.screen_stack) == 1:
            self.rebuild()

    def current(self):
        i = self.items.highlighted
        return (
            self.visible_rows[i]
            if i is not None and i < len(self.visible_rows)
            else None
        )

    def rebuild(self):
        old = self.current()
        now = datetime.now().astimezone()
        kind = self.kinds[self.kind_index]
        self.visible_rows = select(
            self.rows,
            now,
            self.query_one("#query", Input).value,
            kind,
            starred=self.starred,
            all_items=self.history,
        )
        title = f"{kind or '全部类型'}  /  {len(self.visible_rows)} 项   {'★ 已收藏' if self.starred else ''}   {'含历史' if self.history else '进行中'}"
        self.query_one("#summary", Static).update(title)
        self.items.clear_options()
        options = []
        for r in self.visible_rows:
            t, p = r.track, r.personal
            entry = Table.grid(expand=True)
            entry.add_column(width=2)
            entry.add_column(ratio=1)
            label = Text(r.display_title, style="bold")
            label.append("\n" + str(r.day() or "—") + "  ", "#99b7d6")
            n = (r.day() - now.date()).days if r.day() else 999
            label.append(
                r.left(now),
                "#ff8779" if n <= 7 else "#ffce77" if n <= 30 else "#63e8d3",
            )
            label.append(
                "  " + t.name + (" ⚠" if t.verification == "conflict" else ""), "dim"
            )
            entry.add_row("★" if p.starred else "", label)
            options.append(entry)
        self.items.add_options(options)
        if options:
            self.items.highlighted = (
                self.visible_rows.index(old) if old in self.visible_rows else 0
            )
        self.details()

    def details(self):
        r = self.current()
        self.query_one("#detail", Static).update(
            r.details(datetime.now().astimezone())
            if r
            else "没有匹配项，Esc 清除搜索。"
        )

    def on_option_list_option_highlighted(self):
        self.details()
        self.query_one("#right").scroll_home(animate=False)

    def on_input_changed(self):
        self.rebuild()

    def on_input_submitted(self):
        self.items.focus()

    def action_search(self):
        self.query_one(Input).focus()

    def action_clear(self):
        self.query_one(Input).value = ""
        self.items.focus()

    def action_down(self):
        self.items.action_cursor_down()

    def action_up(self):
        self.items.action_cursor_up()

    def action_filter(self):
        self.kind_index = (self.kind_index + 1) % len(self.kinds)
        self.rebuild()

    def action_bookmarks(self):
        self.starred = not self.starred
        self.rebuild()

    def action_all(self):
        self.history = not self.history
        self.rebuild()

    def action_star(self):
        if r := self.current():
            try:
                r.personal = save(r.track.id, starred=not r.personal.starred)
            except (OSError, ValueError) as e:
                self.notify(str(e), severity="error")
                return
            self.rebuild()

    def action_edit(self):
        if r := self.current():

            def update(p):
                if p:
                    self.rows = load()
                    self.rebuild()
                    for i, row in enumerate(self.visible_rows):
                        if row.track.id == r.track.id:
                            self.items.highlighted = i
                            break

            self.push_screen(Editor(r), update)

    def action_open(self):
        if r := self.current():
            webbrowser.open(str(r.venue.source))

    def reload_library(self, key=None):
        self.rows = load()
        if isinstance(key, str):
            self.starred = False
            self.kind_index = 0
            self.action_clear()
            added = [r for r in self.rows.values() if r.venue.subscription == key]
            now = datetime.now().astimezone()
            if added and all(r.left(now) == "已过" for r in added):
                self.history = True
                self.notify("订阅已保存，本届已截止，已显示历史记录")
            else:
                self.notify("已保存订阅 " + key)
        self.rebuild()
        if isinstance(key, str):
            for i, row in enumerate(self.visible_rows):
                if row.venue.subscription == key:
                    self.items.highlighted = i
                    break

    def action_add(self):
        self.push_screen(Add(), self.reload_library)

    def action_subscriptions(self):
        self.push_screen(Manager(), self.reload_library)

    def action_inbox(self):
        self.push_screen(Manager(True), self.reload_library)
