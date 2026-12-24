import webbrowser

from rich.text import Text
from textual import work
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Select, Static

from .core import catalog, library, read_state
from .fetch import Page, event_hint, fetch, network_call
from .health import describe, summary
from .subscriptions import add, parse_dates, review, toggle

MODES = {
    "annual": "年度会议",
    "workshop": "年度 Workshop",
    "journal": "常规期刊",
    "feed": "专刊订阅源",
    "single": "单个专刊",
}


class Dialog(ModalScreen):
    BINDINGS = [("escape", "dismiss", "取消")]
    DEFAULT_CSS = """
    Dialog {align:center middle; background:#060b15 70%;}
    Dialog > VerticalScroll {width:94%; max-width:94; height:94%; background:#142740; padding:1 2; border:round #63e8d3;}
    Dialog Horizontal {height:auto;}
    Add Input {height:1; border:none; margin-bottom:1;}
    Add Input:focus {background:#204667; border:none;}
    Add Button {height:1; min-height:1; border:none;}
    Dialog Button {min-width:10; margin-right:1;}
    Dialog Input, Dialog Select {width:1fr;}
    Dialog #info {color:#ffce77; height:auto;}
    Dialog OptionList {height:1fr; min-height:5;}
    Dialog #preview {height:auto; max-height:9; overflow-y:auto;}
    """

    def info(self, message):
        self.query_one("#info", Static).update(message)


class Add(Dialog):
    AUTO_FOCUS = "#url"
    BINDINGS = [("ctrl+s", "save", "确认保存"), ("ctrl+r", "fetch", "读取网址")]

    def action_fetch(self):
        self.query_one("#fetch", Button).press()

    def action_save(self):
        self.query_one("#save", Button).press()

    def on_select_changed(self, event):
        self.field("keywords").display = event.value == "feed"
        self.field("year").display = event.value in ("annual", "workshop")
        self.field("dates").display = event.value in ("annual", "workshop", "single")
        self.query_one("#date_help").display = self.field("dates").display
        self.field("fallback").display = self.field("dates").display
        self.field("event_end").display = self.field("year").display

    page = None
    original = ""

    def compose(self):
        with VerticalScroll():
            yield Static(
                "新增订阅   ·   输入官网或 CFP 地址，Enter 读取，Ctrl+S 保存，Esc 取消"
            )
            with Horizontal():
                yield Input(placeholder="https://…", id="url")
                yield Button("Ctrl+R 读取", id="fetch", variant="primary")
            yield Static(
                "无法读取时可手填。保存前请核对类型、年份与各通道日期。",
                id="info",
                markup=False,
            )
            yield Input(placeholder="名称", id="name")
            with Horizontal():
                yield Select(
                    [(v, k) for k, v in MODES.items()],
                    id="mode",
                    allow_blank=False,
                    value="annual",
                )
                yield Input(placeholder="会议年份 YYYY", id="year")
            yield Static(
                "投稿日期   ·   YYYY-MM-DD 或 Regular=2028-01-10; WiP=2028-02-01，留空待定",
                id="date_help",
            )
            yield Input(placeholder="会议、Workshop 和单个专刊使用", id="dates")
            yield Input(
                placeholder="当届官方备用链接（可选，多个用空格分隔）", id="fallback"
            )
            yield Input(
                placeholder="会议结束日 YYYY-MM-DD（可选，用于下届检查）",
                id="event_end",
            )
            yield Input(placeholder="研究标签，逗号分隔（可选）", id="tags")
            yield Input(
                placeholder="专刊列表标题关键词，逗号分隔，留空全部（可选）",
                id="keywords",
            )
            yield Button("Ctrl+S 确认保存", id="save", variant="success")

    def field(self, key):
        return self.query_one("#" + key, Input)

    def value(self, key):
        return self.field(key).value.strip()

    def on_input_submitted(self, event):
        if event.input.id == "url":
            self.retrieve()

    def on_button_pressed(self, event):
        if event.button.id == "fetch":
            self.retrieve()
            return
        try:
            url = self.value("url")
            if self.page and url != self.original:
                raise ValueError("网址已修改，请重新读取")
            page = (
                self.page.model_copy(deep=True)
                if self.page
                else Page(url=url, title="", text="")
            )
            page.title = self.value("name")
            dates = (
                parse_dates(self.value("dates")) if self.field("dates").display else {}
            )
            page.evidence = {
                k: v
                for k, v in page.evidence.items()
                if dates.get(k) == page.dates.get(k)
            }
            page.dates = dates
            mode = self.query_one(Select).value
            year = (
                int(self.value("year"))
                if mode in ("annual", "workshop") and self.value("year")
                else None
            )

            def values(key):
                return [
                    t.strip()
                    for t in self.value(key).replace("，", ",").split(",")
                    if t.strip()
                ]

            key = add(
                page,
                mode,
                year,
                values("tags"),
                values("keywords"),
                fallback_urls=self.value("fallback").split()
                if self.field("fallback").display
                else [],
                event_end=(self.value("event_end") or None) if year else None,
            )
        except (OSError, ValueError) as exc:
            self.info(str(exc))
            self.query_one("#info").scroll_visible()
            return
        self.dismiss(key)

    @work(exclusive=True)
    async def retrieve(self):
        url = self.original = self.value("url")
        if not url:
            return
        self.page = None
        self.info("正在读取网页，超时将自动重试一次…")
        for key in ("name", "year", "dates"):
            self.field(key).value = ""
        save = self.query_one("#save", Button)
        save.disabled = True
        try:
            page = await network_call(fetch, url)
        except ValueError as exc:
            if self.is_mounted and self.value("url") == url:
                message = str(exc).splitlines()[0]
                if hint := event_hint(url):
                    self.field("name").value, self.field("year").value = hint
                    self.query_one(Select).value = "annual"
                    message += (
                        " · 仅按网址推测名称和年份，可留空日期保存，稍后在订阅中检查"
                    )
                else:
                    message += " · 可手动填写"
                self.info(message)
            return
        finally:
            save.disabled = False
        if not self.is_mounted or self.value("url") != url:
            return
        self.page = page
        self.field("name").value = page.title
        self.field("year").value = str(page.year or "")
        self.field("dates").value = "; ".join(f"{k}={v}" for k, v in page.dates.items())
        self.query_one(Select).value = (
            "workshop"
            if page.mode == "annual" and "workshop" in page.title.casefold()
            else page.mode
        )
        self.info(
            "请核对 · "
            + (
                " / ".join(page.evidence.values())[:260]
                or "未提取到明确投稿日期，可手填"
            )
        )
        self.field("name").focus()


class Manager(Dialog):
    BINDINGS = [
        ("r", "button('one')", "检查此项"),
        ("R", "button('all')", "检查全部"),
        ("p", "button('pause')", "暂停/恢复"),
        ("y", "button('approve')", "接受"),
        ("n", "button('reject')", "忽略"),
        ("o", "button('open')", "官网"),
        ("j", "move(1)", "下一项"),
        ("k", "move(-1)", "上一项"),
        ("ctrl+down", "detail(1)", "详情下滚"),
        ("ctrl+up", "detail(-1)", "详情上滚"),
    ]

    def action_button(self, key):
        # Only activate buttons present in the current dialog.
        for button in self.query(Button):
            if button.id == key:
                button.press()
                return

    def action_move(self, direction):
        options = self.query_one(OptionList)
        options.focus()
        if direction > 0:
            options.action_cursor_down()
        else:
            options.action_cursor_up()

    def action_detail(self, direction):
        self.query_one("#preview", Static).scroll_relative(
            y=direction * 3, animate=False
        )

    def __init__(self, inbox=False):
        super().__init__()
        self.inbox = inbox
        self.keys = []

    def compose(self):
        with VerticalScroll():
            yield Static(
                "待审核   ·   确认后更新投稿列表"
                if self.inbox
                else "长期订阅   ·   暂停后保留已有记录"
            )
            yield OptionList()
            yield Static("", id="preview", markup=False)
            yield Static("↑↓ / j k 选项 · Ctrl+↑↓ 滚动详情", id="info", markup=False)
            with Horizontal():
                if self.inbox:
                    yield Button("y 接受", id="approve", variant="success")
                    yield Button("n 忽略", id="reject")
                else:
                    yield Button("r 检查此项", id="one")
                    yield Button("R 检查全部", id="all")
                    yield Button("p 暂停/恢复", id="pause")
                yield Button("o 官网", id="open")
                yield Button("Esc 返回", id="back")

    def on_mount(self):
        self.refresh_list()
        if self.app.syncing:
            self.info(self.app.progress())

    def refresh_list(self, *, focus=True):
        previous = self.current()
        self.lib = library()
        self.sources, venues = catalog(self.lib)
        self.items_by_source = {
            sid: [v for v in venues.values() if v.subscription == sid]
            for sid in self.sources
        }
        workshops = {v.subscription for v in venues.values() if v.kind == "workshop"}
        self.categories = {
            key: (
                "workshop"
                if source.mode == "annual" and key in workshops
                else source.mode
            )
            for key, source in self.sources.items()
        }
        aliases = read_state().get("_aliases", {})
        data = self.lib.inbox if self.inbox else self.sources
        self.keys = list(data)
        if not self.inbox:
            order = list(MODES)
            self.keys.sort(key=lambda key: order.index(self.categories[key]))
        options = self.query_one(OptionList)
        selected = (
            self.keys.index(previous)
            if previous in self.keys
            else (options.highlighted or 0)
        )
        options.clear_options()
        for key in self.keys:
            item = data[key]
            label = (
                f"{item.reason} · {item.venue.display(aliases.get(item.venue.alias_key))}"
                if self.inbox
                else f"{'暂停' if key in self.lib.paused else '追踪'}  {aliases.get('series:' + key, item.name)} · {MODES[self.categories[key]]}"
            )
            if not self.inbox:
                status, _ = summary(self.lib, key, self.items_by_source[key])
                label += "  ·  " + status
            options.add_option(Text(label))
        if data:
            options.highlighted = min(selected, len(data) - 1)
        if focus:
            options.focus()
        self.preview()

    def current(self):
        i = self.query_one(OptionList).highlighted
        if i is not None and i < len(self.keys):
            return self.keys[i]

    def on_option_list_option_highlighted(self):
        self.preview()

    def preview(self):
        key = self.current()
        message = "暂无待审核项目"
        if key and self.inbox:
            c = self.lib.inbox[key]
            message = "\n".join(
                [
                    str(c.venue.source),
                    *(f"{t.name}  {t.deadline or '待定'}" for t in c.venue.tracks),
                    c.evidence,
                ]
            )
        elif key:
            message = describe(self.lib, self.sources[key], self.items_by_source[key])
            if self.sources[key].mode == "feed":
                keywords = "、".join(self.sources[key].keywords) or "全部主题"
                message += f"\n专刊关键词 · {keywords}"
        preview = self.query_one("#preview", Static)
        preview.update(message)
        if key != getattr(self, "_preview_key", None):
            preview.scroll_home(animate=False)
            self._preview_key = key

    def on_button_pressed(self, event):
        action = event.button.id
        if action == "back":
            self.dismiss(True)
            return
        key = self.current()
        if not key:
            return
        try:
            if action == "open":
                webbrowser.open(
                    str(
                        self.lib.inbox[key].venue.source
                        if self.inbox
                        else self.sources[key].url
                    )
                )
            elif action in ("all", "one"):
                self.app.start_sync(force=True, key=key if action == "one" else None)
            else:
                if action == "pause":
                    toggle(key)
                else:
                    review(key, action == "approve", expected=self.lib.inbox[key])
                self.refresh_list()
        except (OSError, ValueError) as exc:
            self.info(str(exc))
