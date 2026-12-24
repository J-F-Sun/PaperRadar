import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator

Status = Literal["watching", "writing", "submitted", "skipped"]
Kind = Literal["conference", "workshop", "si", "journal", "watchlist"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Personal(Model):
    starred: bool = False
    status: Status = "watching"
    goal: date | None = None
    note: str = ""


class Track(Model):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    verification: Literal[
        "confirmed", "conflict", "extended", "estimated", "rolling", "pending"
    ]
    deadline: date | None = None
    previous: date | None = None
    clock: time | None = None
    zone: str | None = None
    hint: str = ""

    @model_validator(mode="after")
    def validate_dates(self):
        if (self.verification in ("confirmed", "conflict", "extended")) != (
            self.deadline is not None
        ):
            raise ValueError(
                "仅已核实或有官方来源冲突的日期可填 deadline，其余请用 hint"
            )
        if self.verification == "conflict" and not self.hint:
            raise ValueError("来源冲突需在 hint 中说明依据")
        if self.verification == "extended" and not (
            self.previous and self.previous < self.deadline
        ):
            raise ValueError("延期需提供原日期")
        if (self.clock is None) != (self.zone is None) or (
            self.clock and not self.deadline
        ):
            raise ValueError("精确截止需日期、时间和时区")
        if self.clock and self.clock.tzinfo:
            raise ValueError("clock 请用当地时间，时区单独指定")
        try:
            self.instant()
        except ZoneInfoNotFoundError as e:
            raise ValueError(str(e)) from e
        return self

    def instant(self):
        if self.zone:
            tz = (
                timezone(timedelta(hours=-12))
                if self.zone == "AoE"
                else ZoneInfo(self.zone)
            )
            return datetime.combine(self.deadline, self.clock, tzinfo=tz)


class Subscription(Model):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=1)
    mode: Literal["annual", "journal", "feed", "single"]
    url: HttpUrl
    keywords: list[str] = []


class Venue(Model):
    subscription: str | None = None
    edition: int | None = Field(None, ge=1900, le=2199)
    title: str
    kind: Kind
    tags: list[str]
    event_end: date | None = None
    fallback_urls: list[HttpUrl] = []
    source: HttpUrl
    checked: date
    notes: str
    tracks: list[Track] = Field(min_length=1)

    @property
    def alias_key(self):
        if self.subscription and self.kind != "si":
            return "series:" + self.subscription
        return "venue:" + self.tracks[0].id

    def display(self, alias: str | None):
        if not alias:
            return self.title
        return f"{alias} {self.edition}" if self.edition else alias


class Row(Model):
    venue: Venue
    track: Track
    personal: Personal
    alias: str = ""

    @property
    def display_title(self):
        return self.venue.display(self.alias)

    def local(self):
        stamp = self.track.instant()
        return stamp.astimezone() if stamp else None

    def day(self):
        return self.local().date() if self.local() else self.track.deadline

    def left(self, now):
        if stamp := self.local():
            secs = (stamp - now).total_seconds()
            if secs < 0:
                return "已过"
            return f"{int(secs // 86400)}d {int(secs // 3600 % 24):02}h {int(secs // 60 % 60):02}m"
        if day := self.day():
            n = (day - now.date()).days
            return "已过" if n < 0 else "今天" if not n else f"{n}d"
        return self.track.verification

    def details(self, now):
        t, v, p = self.track, self.venue, self.personal
        lines = [
            v.title,
            t.name + " · " + t.id,
            f"订阅  {v.subscription or '—'}",
            " / ".join(v.tags),
            "",
            f"{t.verification} · {self.left(now)}",
        ]
        if t.deadline:
            lines.append(
                f"原时区  {t.deadline} {t.clock:%H:%M} {t.zone}"
                if t.zone
                else f"截稿日  {t.deadline}（时刻未核实）"
            )
        if self.local():
            lines.append(f"本地    {self.local():%Y-%m-%d %H:%M %Z}")
        if t.previous:
            lines.append(f"延期前  {t.previous}")
        lines.extend(
            [
                t.hint,
                v.notes,
                "",
                f"{'★' if p.starred else '☆'} {p.status}   个人目标 {p.goal or '—'}",
                p.note,
                "",
                f"查阅于 {v.checked}",
                str(v.source),
            ]
        )
        return "\n".join(lines)


def state_path():
    return Path(
        os.getenv(
            "PAPERRADAR_STATE", Path.home() / ".local/share/paperradar/state.json"
        )
    ).expanduser()


def read_state():
    path = state_path()
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(state, dict):
        raise ValueError(f"个人状态必须为对象 {path}")
    for key, value in state.items():
        if key == "_aliases":
            TypeAdapter(dict[str, str]).validate_python(value)
        else:
            Personal.model_validate(value)
    return state


def save(key, *, venue: Venue | None = None, alias: str | None = None, **changes):
    state = read_state()
    p = Personal.model_validate({**state.get(key, {}), **changes})
    if alias is not None and venue is not None:
        alias = " ".join(alias.split())
        if venue.edition:
            alias = alias.removesuffix(f" {venue.edition}").strip()
        aliases = state.setdefault("_aliases", {})
        if alias:
            aliases[venue.alias_key] = alias
        else:
            aliases.pop(venue.alias_key, None)
    state[key] = p.model_dump(mode="json")
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    Path(f.name).replace(path)
    return p


class Candidate(Model):
    venue: Venue
    reason: str
    evidence: str
    base: Venue | None = None


class Report(Model):
    status: Literal["正常", "等待发布", "访问受限", "网络异常", "解析异常"]
    detail: str = ""
    url: str = ""
    fallback: bool = False

    @property
    def failed(self):
        return self.status not in ("正常", "等待发布")


class Library(Model):
    reports: dict[str, dict[str, Report]] = {}
    successes: dict[str, dict[str, datetime]] = {}

    subscriptions: dict[str, Subscription] = {}
    venues: dict[str, Venue] = {}
    paused: set[str] = set()
    inbox: dict[str, Candidate] = {}
    dismissed: dict[str, str] = {}
    checks: dict[str, str] = {}
    attempts: dict[str, dict[str, datetime]] = {}
    failures: dict[str, dict[str, str]] = {}
    fingerprints: dict[str, str] = {}


def library_path():
    path = state_path()
    return path.with_name(path.stem + ".subscriptions.json")


def library():
    path = library_path()
    return (
        Library.model_validate_json(path.read_bytes()) if path.exists() else Library()
    )


def store_library(lib):
    catalog(lib)
    path = library_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        f.write(lib.model_dump_json(indent=2))
    Path(f.name).replace(path)


def catalog(lib):
    folder = Path(
        os.getenv("PAPERRADAR_DATA", Path(__file__).parent / "data")
    ).expanduser()
    sources = {}
    config = folder / "subscriptions.yaml"
    if config.exists():
        for item in yaml.safe_load(config.read_text(encoding="utf-8")):
            sub = Subscription.model_validate(item)
            if sub.id in sources:
                raise ValueError(f"重复订阅 {sub.id}")
            sources[sub.id] = sub
    sources.update(lib.subscriptions)
    venues = {}
    for file in sorted(folder.glob("*.yml")):
        entries = yaml.safe_load(file.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise ValueError(f"{file} 应包含 YAML 列表")
        for entry in entries:
            v = Venue.model_validate(entry)
            key = v.tracks[0].id
            if key in venues:
                raise ValueError(f"重复 ID {key}")
            venues[key] = v
    # Older local overrides contain no event metadata. Keep their reviewed dates.
    for key, local in lib.venues.items():
        default = venues.get(key)
        if (
            default
            and local.subscription == default.subscription
            and local.edition == default.edition
        ):
            local = local.model_copy(
                update={
                    "event_end": local.event_end or default.event_end,
                    "fallback_urls": local.fallback_urls or default.fallback_urls,
                }
            )
        venues[key] = local
    seen = set()
    for key, v in venues.items():
        if key != v.tracks[0].id:
            raise ValueError(f"项目 ID 不一致 {key}")
        if v.subscription and config.exists() and v.subscription not in sources:
            raise ValueError(f"未知订阅 {v.subscription}")
        for t in v.tracks:
            if t.id in seen:
                raise ValueError(f"重复 ID {t.id}")
            seen.add(t.id)
    if not venues:
        raise ValueError(f"未找到数据 {folder}")
    return sources, venues


def load():
    state = read_state()
    _, venues = catalog(library())
    return {
        t.id: Row(
            venue=v,
            track=t,
            personal=state.get(t.id, {}),
            alias=state.get("_aliases", {}).get(v.alias_key, ""),
        )
        for v in venues.values()
        for t in v.tracks
    }


def select(
    rows, now, query="", kind=None, tag=None, starred=False, days=None, all_items=False
):
    result = []
    for r in rows.values():
        v, t, p = r.venue, r.track, r.personal
        if (
            kind
            and v.kind != kind
            or tag
            and tag not in v.tags
            or starred
            and not p.starred
        ):
            continue
        if (
            query.casefold()
            not in " ".join(
                [
                    v.title,
                    r.display_title,
                    t.id,
                    t.name,
                    t.hint,
                    *v.tags,
                    v.notes,
                    p.note,
                ]
            ).casefold()
        ):
            continue
        if not all_items and (
            p.status in ("submitted", "skipped") or r.left(now) == "已过"
        ):
            continue
        if days is not None and (
            not r.day() or not 0 <= (r.day() - now.date()).days <= days
        ):
            continue
        result.append(r)
    return sorted(result, key=lambda r: (r.day() or date.max, r.track.id))
