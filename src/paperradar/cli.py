import json
from datetime import datetime

import typer
import yaml
from rich.console import Console
from rich.table import Table
from rich.text import Text

from .core import Kind, Status, load, save, select

app = typer.Typer(
    help="PaperRadar · 会议与专刊投稿追踪", pretty_exceptions_enable=False
)
console = Console()


def data():
    try:
        return load()
    except (OSError, ValueError, TypeError, yaml.YAMLError) as e:
        raise typer.BadParameter(str(e)) from e


def find(key):
    row = data().get(key)
    if not row:
        raise typer.BadParameter(f"找不到 {key}，用 radar list --all 查看 ID")
    return row


def render(rows, now, as_json):
    if as_json:
        typer.echo(
            json.dumps(
                [
                    {
                        "id": r.track.id,
                        "venue": r.venue.model_dump(mode="json", exclude={"tracks"}),
                        "track": r.track.model_dump(mode="json"),
                        "personal": r.personal.model_dump(mode="json"),
                        "local": r.local().isoformat() if r.local() else None,
                        "left": r.left(now),
                    }
                    for r in rows
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    table = Table(
        title=f"PaperRadar   /   {now:%Y-%m-%d}   ·   {len(rows)}",
        header_style="bold cyan",
        expand=True,
        padding=(0, 1),
    )
    table.add_column("截稿日", no_wrap=True)
    table.add_column("剩余", no_wrap=True)
    table.add_column("会议 / 专刊", ratio=2)
    table.add_column("ID", style="cyan")
    for r in rows:
        t, p = r.track, r.personal
        days = (r.day() - now.date()).days if r.day() else 999
        color = (
            "dim"
            if days < 0
            else "red"
            if days <= 7
            else "yellow"
            if days <= 30
            else "green"
            if r.day()
            else "dim"
        )
        label = ("★ " if p.starred else "") + r.venue.title
        if r.venue.kind != "si":
            label += " · " + t.name
        if t.previous:
            label += " (延期)"
        if t.verification == "conflict":
            label += " ⚠ 需复核"
        if p.status != "watching":
            label += " · " + p.status
        if p.goal:
            label += f" · 目标 {p.goal}"
        table.add_row(
            str(r.day() or "—"), Text(r.left(now), style=color), Text(label), t.id
        )
    console.print(table)
    console.print("精确时间按本机时区显示，其余按 CFP 日期计日。", style="dim")


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context, version: bool = typer.Option(False, "--version")):
    if version:
        from importlib.metadata import version as package_version

        typer.echo(package_version("paperradar"))
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        now = datetime.now().astimezone()
        render(select(data(), now), now, False)


@app.command("list")
def listing(
    kind: Kind | None = typer.Option(None, "--type"),
    tag: str | None = None,
    days: int | None = typer.Option(None, min=0),
    starred: bool = False,
    all_items: bool = typer.Option(False, "--all"),
    as_json: bool = typer.Option(False, "--json"),
    query: str = "",
):
    """筛选投稿机会，--all 含过期、已投和跳过项。"""
    now = datetime.now().astimezone()
    render(
        select(data(), now, query, kind, tag, starred, days, all_items), now, as_json
    )


@app.command()
def search(query: str):
    """搜索标题、标签、ID 和备注。"""
    now = datetime.now().astimezone()
    render(select(data(), now, query), now, False)


@app.command("next")
def upcoming():
    """最近一个有明确截止日的投稿项。"""
    now = datetime.now().astimezone()
    render([r for r in select(data(), now) if r.day()][:1], now, False)


@app.command()
def show(key: str):
    """查看原始时间、个人计划与官方来源。"""
    console.print(Text(find(key).details(datetime.now().astimezone())))


@app.command("set")
def edit(
    key: str,
    star: bool | None = typer.Option(None, "--star/--no-star"),
    status: Status | None = None,
    goal: str | None = typer.Option(None, help="YYYY-MM-DD 或 - 清除"),
    note: str | None = None,
):
    """更新个人状态，不修改 CFP 数据。"""
    find(key)
    changes = {
        k: v
        for k, v in {
            "starred": star,
            "status": status,
            "goal": goal,
            "note": note,
        }.items()
        if v is not None
    }
    if goal == "-":
        changes["goal"] = None
    if not changes:
        raise typer.BadParameter("请指定要更新的字段")
    try:
        save(key, **changes)
    except (ValueError, OSError) as e:
        raise typer.BadParameter(str(e)) from e
    show(key)


@app.command()
def check():
    """离线校验 YAML 和个人记录。"""
    rows = data()
    typer.echo(
        f"OK · {len({str(r.venue.source) for r in rows.values()})} sources · {len(rows)} tracks · {sum(bool(r.day()) for r in rows.values())} dated"
    )


@app.command()
def tui():
    """打开交互式工作台。"""
    from .ui import Radar

    Radar(data()).run()
