import asyncio
import webbrowser

from rich.text import Text
from textual import work
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Select, Static

from .core import catalog, library, read_state
from .fetch import Page, event_hint, fetch
from .subscriptions import add, parse_dates, review, toggle, update

MODES = {
    "annual": "年度会议 / Workshop",
    "journal": "常规期刊",
    "feed": "专刊列表",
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
    BINDINGS = [("ctrl+s", "save", "确认保存")]

    def action_save(self):
        self.query_one("#save", Button).press()

    def on_select_changed(self, event):
        self.field("keywords").display = event.value == "feed"
        self.field("year").display = event.value == "annual"
        self.field("dates").display = event.value in ("annual", "single")
        self.query_one("#date_help").display = self.field("dates").display

    page = None
    original = ""

    def compose(self):
        with VerticalScroll():
            yield Static(
                "新增订阅   ·   输入官网或 CFP 地址，Enter 读取，Ctrl+S 保存，Esc 取消"
            )
            with Horizontal():
                yield Input(placeholder="https://…", id="url")
                yield Button("读取", id="fetch", variant="primary")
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
            yield Input(placeholder="仅会议和单个专刊使用", id="dates")
            yield Input(placeholder="研究标签，逗号分隔（可选）", id="tags")
            yield Input(
                placeholder="专刊列表标题关键词，逗号分隔，留空全部（可选）",
                id="keywords",
            )
            yield Button("确认保存", id="save", variant="success")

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
                if mode == "annual" and self.value("year")
                else None
            )

            def values(key):
                return [
                    t.strip()
                    for t in self.value(key).replace("，", ",").split(",")
                    if t.strip()
                ]

            key = add(page, mode, year, values("tags"), values("keywords"))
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
            page = await asyncio.to_thread(fetch, url)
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
        self.query_one(Select).value = page.mode
        self.info(
            "请核对 · "
            + (
                " / ".join(page.evidence.values())[:260]
                or "未提取到明确投稿日期，可手填"
            )
        )
        self.field("name").focus()


class Manager(Dialog):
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
            yield Static("Esc 返回", id="info", markup=False)
            with Horizontal():
                if self.inbox:
                    yield Button("接受", id="approve", variant="success")
                    yield Button("忽略", id="reject")
                else:
                    yield Button("检查此项", id="one")
                    yield Button("检查全部", id="all")
                    yield Button("暂停/恢复", id="pause")
                yield Button("官网", id="open")
                yield Button("返回", id="back")

    def on_mount(self):
        self.refresh_list()

    def refresh_list(self):
        self.lib = library()
        self.sources, _ = catalog(self.lib)
        aliases = read_state().get("_aliases", {})
        data = self.lib.inbox if self.inbox else self.sources
        self.keys = list(data)
        options = self.query_one(OptionList)
        selected = options.highlighted or 0
        options.clear_options()
        for key, item in data.items():
            label = (
                f"{item.reason} · {item.venue.display(aliases.get(item.venue.alias_key))}"
                if self.inbox
                else f"{'暂停' if key in self.lib.paused else '追踪'}  {aliases.get('series:' + key, item.name)} · {MODES[item.mode]}"
            )
            options.add_option(Text(label))
        if data:
            options.highlighted = min(selected, len(data) - 1)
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
            message = f"{key}  ·  {self.sources[key].url}\n{self.lib.checks.get(key, '尚未检查')}"
        self.query_one("#preview", Static).update(message)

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
                self.sync_sources(key if action == "one" else None)
            else:
                if action == "pause":
                    toggle(key)
                else:
                    review(key, action == "approve")
                self.refresh_list()
        except (OSError, ValueError) as exc:
            self.info(str(exc))

    @work(exclusive=True)
    async def sync_sources(self, key):
        self.info("正在检查，请稍候…")
        buttons = list(self.query(Button))
        for button in buttons:
            button.disabled = True
        try:
            await asyncio.to_thread(update, key)
            if self.is_mounted:
                self.refresh_list()
                self.info(
                    f"已检查，待审核 {len(self.lib.inbox)} 条。查看每项结果，Esc 返回后按 i 审核。"
                )
        except (OSError, ValueError) as exc:
            if self.is_mounted:
                self.info(str(exc))
        finally:
            for button in buttons:
                button.disabled = False
