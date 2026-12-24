import asyncio
import webbrowser
from datetime import datetime
from typing import get_args

from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Input, OptionList, Select, Static

from .core import Status, library, load, save, select
from .dialogs import Add, Manager
from .fetch import network_call
from .health import summary
from .subscriptions import apply_result, inspect_source, jobs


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
            yield Button("Ctrl+S 保存", variant="primary")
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


class Shortcuts(ModalScreen):
    BINDINGS = [("escape", "dismiss", "返回"), ("question_mark", "dismiss", "返回")]
    DEFAULT_CSS = """
    Shortcuts {align: center middle; background: #060b15 65%;}
    Shortcuts VerticalScroll {width: 92%; max-width: 62; height: auto; max-height: 96%; background: #142740; border: round #63e8d3; padding: 0 2;}
    """

    def compose(self):
        with VerticalScroll():
            yield Static("[bold #63e8d3]快捷键[/]    Esc 或 ? 返回")
            for title, rows in (
                (
                    "浏览与筛选",
                    [
                        ("↑ / k   ↓ / j", "上移、下移"),
                        ("/   Enter   Esc", "搜索、返回列表、清除搜索"),
                        ("f / F", "正向、反向切换类型"),
                        ("H", "回到首页，重置筛选"),
                        ("h", "显示或隐藏历史"),
                        ("s / b", "切换收藏、只看收藏"),
                    ],
                ),
                (
                    "投稿与订阅",
                    [
                        ("e / o", "编辑投稿信息、打开官网"),
                        ("a / u", "添加订阅、管理订阅与查看异常"),
                        ("r / i", "刷新启用的订阅、审核变更"),
                    ],
                ),
                (
                    "订阅与审核弹窗",
                    [
                        ("r / R / p", "检查此项、检查全部、暂停或恢复"),
                        ("y / n", "接受、忽略审核项"),
                        ("o / Esc", "打开官网、返回"),
                        ("Ctrl+↑ / ↓", "向上或向下滚动详情"),
                    ],
                ),
                (
                    "操作",
                    [
                        ("Tab / Shift+Tab", "切换控件"),
                        ("Ctrl+R / Ctrl+S", "读取网址、保存表单"),
                        ("Enter", "网址栏读取、确认选中按钮"),
                        ("Esc", "关闭弹窗"),
                        ("? / Ctrl+P", "快捷键列表、命令面板"),
                        ("q", "退出"),
                    ],
                ),
            ):
                grid = Table.grid(expand=True)
                grid.add_column(width=18, style="bold #ffce77")
                grid.add_column(ratio=1)
                for key, description in rows:
                    grid.add_row(key, description)
                yield Static(f"[bold #63e8d3]{title}[/]")
                yield Static(grid)


PROJECT_TYPES = {
    None: "全部类型",
    "conference": "Conference",
    "workshop": "Workshop",
    "si": "Special Issue",
    "journal": "Journal",
}


def project_rows(rows):
    return {key: row for key, row in rows.items() if row.venue.kind in PROJECT_TYPES}


class Radar(App):
    TITLE = "PaperRadar"
    CSS = """
    Screen {background: #0e1726;}
    Header, Footer {background: #142740;}
    #sync {height: 1; padding: 0 1; background: #142740; color: #bcd2ea;}
    #summary {height: 1; padding: 0 1; color: #63e8d3; text-style: bold;}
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
        ("s", "star", "收藏"),
        ("o", "open", "官网"),
        ("q", "quit", "退出"),
        Binding("question_mark", "shortcuts", "快捷键", key_display="?"),
        Binding("F", "reverse_filter", "反向类型", show=False),
        Binding("H", "home", "首页", show=False),
        Binding("r", "refresh_sources", "刷新", show=False),
        Binding("a", "add", "添加", show=False),
        Binding("u", "subscriptions", "订阅", show=False),
        Binding("i", "inbox", "审核", show=False),
        Binding("b", "bookmarks", "只看收藏", show=False),
        Binding("h", "all", "历史", show=False),
        Binding("e", "edit", "编辑", show=False),
        Binding("escape", "clear", "清除", show=False),
        Binding("j", "down", "下移", show=False),
        Binding("k", "up", "上移", show=False),
    ]

    def __init__(self, rows, *, assisted=True):
        super().__init__()
        self.assisted = assisted
        self.syncing = False
        self.reminded = set()
        self.finished = self.total = 0
        self.rows = project_rows(rows)
        self.visible_rows = []
        self.kinds = list(PROJECT_TYPES)
        self.kind_index = 0
        self.starred = False
        self.history = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(id="summary")
        yield Static(id="sync", markup=False)
        yield Input(
            placeholder="/ 搜索标题、标签或备注  ·  Enter 返回列表  ·  Esc 清除",
            id="query",
        )
        with Horizontal(id="main"):
            yield OptionList(id="items")
            with VerticalScroll(id="right"):
                yield Static(id="detail", markup=False)
        yield Footer(show_command_palette=False)

    def on_resize(self, event):
        self.screen_stack[0].set_class(event.size.width < 85, "compact")

    def on_mount(self):
        self.items = self.query_one(OptionList)
        self.items.focus()
        self.rebuild()
        self.bar = self.query_one("#sync", Static)
        self.show_status()
        self.set_interval(30, self.tick)
        if self.assisted:
            self.call_after_refresh(self.remind)
            self.call_after_refresh(self.start_sync)
            self.set_interval(300, self.start_sync)
            self.set_interval(300, self.remind)

    def remind(self):
        now = datetime.now().astimezone()
        upcoming = select(self.rows, now, days=7)
        fresh = [r for r in upcoming if (r.track.id, r.day()) not in self.reminded]
        if fresh:
            self.reminded.update((r.track.id, r.day()) for r in fresh)
            first = fresh[0]
            self.notify(
                f"{first.display_title} · {first.track.name}\n{first.day()}  {first.left(now)}",
                title=f"7 天内截稿 · {len(fresh)} 项",
                timeout=5,
            )

    def progress(self):
        return f"检查中 {self.finished}/{self.total}"

    def show_status(self):
        lib = library()
        latest = max(
            (stamp for dates in lib.attempts.values() for stamp in dates.values()),
            default=None,
        )
        mode = "Assisted" if self.assisted else "手动"
        when = latest.astimezone().strftime("%m-%d %H:%M") if latest else "未检查"
        status = self.progress() if self.syncing else f"上次检查 {when}"
        errors = sum(
            summary(
                lib,
                sid,
                [r.venue for r in self.rows.values() if r.venue.subscription == sid],
            )[1]
            for sid in lib.failures
            if sid not in lib.paused
        )
        line = Text(
            mode + "  ·  " + status + "  ·  ", no_wrap=True, overflow="ellipsis"
        )
        line.append(f"i 待审核 {len(lib.inbox)}", "#ffce77" if lib.inbox else "")
        line.append(f"  ·  u 异常 {errors}", "#ff8779" if errors else "")
        self.bar.update(line)

    def action_refresh_sources(self):
        self.start_sync(force=True)

    def start_sync(self, force=False, key=None):
        if self.syncing:
            if force:
                self.notify("检查正在进行，请勿重复刷新")
            return
        try:
            tasks = jobs(key, force)
        except (ValueError, OSError) as exc:
            self.notify(str(exc), severity="error")
            return
        if not tasks:
            self.show_status()
            if force:
                self.notify("没有启用的订阅")
            return
        self.finished = 0
        self.total = len(tasks)
        self.syncing = True
        self.show_status()
        self.check_sources(tasks)

    @work
    async def check_sources(self, tasks):
        limit = asyncio.Semaphore(4)
        before = library().inbox

        async def check(task):
            async with limit:
                if task[1].id in library().paused:
                    return
                result = await network_call(inspect_source, task)
                apply_result(task, result)

        async def run(task):
            try:
                await check(task)
            except Exception as exc:
                self.notify(f"{task[1].name} 检查失败：{exc}", severity="error")
            self.finished += 1
            self.show_status()
            if isinstance(self.screen, Manager):
                self.screen.info(self.progress())
                if not self.screen.inbox:
                    self.screen.refresh_list(focus=False)

        try:
            await asyncio.gather(*(run(task) for task in tasks))
        finally:
            self.syncing = False
        self.show_status()
        lib = library()
        message = f"已检查 {self.total} 个订阅，待审核 {len(lib.inbox)} 条"
        if isinstance(self.screen, Manager):
            self.screen.refresh_list(focus=False)
            self.screen.info(message)
        changed = [c for k, c in lib.inbox.items() if before.get(k) != c]
        if changed:
            candidate = next(
                (c for c in changed if c.reason == "截稿日期变更"), changed[0]
            )
            summary = candidate.reason + " · " + candidate.venue.title
            if candidate.reason == "截稿日期变更":
                summary += "\n" + candidate.evidence.splitlines()[0]
            self.notify(summary, title=f"{len(changed)} 项变动 · 按 i 审核", timeout=7)
        else:
            self.notify(message + " · 按 i 查看变更" if lib.inbox else message)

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
        title = f"{PROJECT_TYPES[kind]}  /  {len(self.visible_rows)} 项   {'★ 已收藏' if self.starred else ''}   {'含历史' if self.history else '进行中'}"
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
        detail = Text(
            r.details(datetime.now().astimezone())
            if r
            else "没有匹配项，Esc 清除搜索。"
        )
        if r and r.track.deadline:
            detail.highlight_regex(
                r"(?m)^(?:截稿日|原时区|本地) +\d{4}-\d{2}-\d{2}.*$", "bold #ff6666"
            )
        self.query_one("#detail", Static).update(detail)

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

    def action_shortcuts(self):
        self.push_screen(Shortcuts())

    def action_home(self):
        self.kind_index = 0
        self.history = self.starred = False
        self.action_clear()
        self.rebuild()
        if self.visible_rows:
            self.items.highlighted = 0
            self.items.scroll_home(animate=False)
            self.details()

    def action_reverse_filter(self):
        self.action_filter(-1)

    def action_filter(self, direction=1):
        self.kind_index = (self.kind_index + direction) % len(self.kinds)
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
                    self.rows = project_rows(load())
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
        self.rows = project_rows(load())
        self.show_status()
        if isinstance(key, str) and library().subscriptions[key].mode == "feed":
            self.notify("专刊订阅源已保存，按 u 管理，按 i 审核新专刊")
            return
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
