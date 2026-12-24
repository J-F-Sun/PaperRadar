"""Subscriptions are persistent. Only reviewed candidates change active projects."""

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from .core import (
    Candidate,
    Report,
    Subscription,
    Track,
    Venue,
    catalog,
    library,
    store_library,
)
from .fetch import Page, category, fetch
from .health import failure, fmt, next_delay, reports


def norm(url):
    return str(url).split("#")[0].rstrip("/")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:12]


def slug(title, url):
    stem = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")[:35]
    return (stem or "source") + "-" + digest(norm(url))


def parse_dates(value):
    dates = {}
    for item in value.split(";"):
        if not item.strip():
            continue
        name, sep, day = item.partition("=")
        if not sep:
            day, name = name, "Regular"
        name = name.strip()
        if not name or name in dates:
            raise ValueError("投稿通道需要唯一名称")
        dates[name] = date.fromisoformat(day.strip())
    return dates


def project(sub, page, kind, year, tags):
    tracks = []
    for name, day in (page.dates or {"Regular": None}).items():
        status = "confirmed" if day else "rolling" if kind == "journal" else "pending"
        key = slug(name, page.url + f"|{year}|{name}")
        tracks.append(
            Track(
                id=key,
                name=name,
                verification=status,
                deadline=day,
                hint=page.evidence.get(name, ""),
            )
        )
    return Venue(
        title=page.title,
        source=page.url,
        subscription=sub.id,
        edition=year,
        kind=kind,
        tags=tags,
        notes="",
        checked=date.today(),
        tracks=tracks,
    )


def add(
    page,
    mode,
    year=None,
    tags=None,
    keywords=None,
    *,
    fallback_urls=None,
    event_end=None,
):
    lib = library()
    sources, venues = catalog(lib)
    from pydantic import HttpUrl

    parsed = HttpUrl(page.url)
    if parsed.username or parsed.password or parsed.port not in (80, 443):
        raise ValueError("请使用不含凭据的标准网页地址")
    url = norm(parsed)
    page = page.model_copy(deep=True, update={"url": str(parsed)})
    if not page.title.strip():
        raise ValueError("请填写名称")
    workshop = mode == "workshop"
    if workshop:
        mode = "annual"
    if mode == "annual" and not year:
        raise ValueError("年度会议需要届次年份")
    if any(norm(s.url) == url for s in sources.values()) or any(
        norm(v.source) == url for v in venues.values()
    ):
        raise ValueError("此 URL 已在订阅或项目中")
    sub = Subscription(
        id=slug(page.title, url),
        name=page.title,
        mode=mode,
        url=page.url,
        keywords=keywords or [],
    )
    lib.subscriptions[sub.id] = sub
    if mode == "feed":
        page.dates = {}
    elif mode == "journal":
        page.dates = {}
        if page.text:
            lib.fingerprints[sub.id] = digest(page.text)
    kind = {
        "feed": "watchlist",
        "journal": "journal",
        "single": "si",
        "annual": "workshop" if workshop else "conference",
    }[mode]
    v = project(sub, page, kind, year if mode == "annual" else None, tags or [])
    v = Venue.model_validate(
        {**v.model_dump(), "fallback_urls": fallback_urls or [], "event_end": event_end}
    )
    if v.event_end and v.event_end.year != year:
        raise ValueError("会议结束日须与届次年份一致")
    if any(
        u.username or u.password or u.port not in (80, 443) for u in v.fallback_urls
    ):
        raise ValueError("请使用不含凭据的标准备用网址")
    lib.venues[v.tracks[0].id] = v
    if mode == "feed":
        discover(lib, sub, page, {**venues, **lib.venues})
    store_library(lib)
    return sub.id


def propose(lib, v, reason, evidence, base=None):
    key = v.tracks[0].id
    candidate = Candidate(venue=v, reason=reason, evidence=evidence, base=base)
    if lib.dismissed.get(key) != signature(candidate):
        lib.inbox[key] = candidate


def signature(candidate):
    return digest(
        candidate.venue.model_dump_json(exclude={"checked"}) + candidate.evidence
    )


def discover(lib, sub, page, venues):
    known = {norm(v.source) for v in venues.values()}
    known.update(
        norm(c.venue.source)
        for c in lib.inbox.values()
        if c.venue.subscription != sub.id
    )
    for title, url in page.links:
        if norm(url) in known or norm(url) == norm(sub.url):
            continue
        if urlsplit(url).hostname != urlsplit(page.url).hostname:
            continue
        if sub.keywords and not any(
            k.casefold() in title.casefold() for k in sub.keywords
        ):
            continue
        if not re.search(
            r"/cfp/[^/?]+|special.issue|/si/|call.for.papers", url + " " + title, re.I
        ):
            continue
        if re.search("closed|archive", title, re.I):
            continue
        item = Page(url=url, title=title, text="")
        if url in page.issue_dates:
            item.dates["Manuscript"] = page.issue_dates[url]
        tags = next(
            (
                v.tags
                for v in venues.values()
                if v.subscription == sub.id and v.kind == "watchlist"
            ),
            [],
        )
        v = project(sub, item, "si", None, tags)
        propose(lib, v, "新专刊", title)
        known.add(norm(url))


def review(key, approve, *, expected=None):
    lib = library()
    _, venues = catalog(lib)
    if key not in lib.inbox:
        raise ValueError("候选已失效")
    c = lib.inbox.pop(key)
    if expected is not None and expected != c:
        raise ValueError("候选内容已更新，请重新核对")
    if approve:
        if c.base is None and any(
            v.subscription == c.venue.subscription
            and v.edition == c.venue.edition
            and norm(v.source) == norm(c.venue.source)
            for v in venues.values()
        ):
            raise ValueError("该项目已存在")
        current = venues.get(key)
        if c.base and current:
            # Metadata added on upgrade does not invalidate an existing proposal.
            metadata = {
                "event_end": current.event_end,
                "fallback_urls": current.fallback_urls,
            }
            c.base = c.base.model_copy(update=metadata)
            c.venue = c.venue.model_copy(update=metadata)
        if current != c.base:
            raise ValueError("原项目已变更，请重新检查")
        lib.venues[key] = c.venue
        lib.dismissed.pop(key, None)
    else:
        lib.dismissed[key] = signature(c)
    store_library(lib)


def toggle(key):
    lib = library()
    if key not in catalog(lib)[0]:
        raise ValueError("未知订阅")
    lib.paused.symmetric_difference_update({key})
    store_library(lib)
    return key not in lib.paused


def compare(lib, v, page, *, fallback=False):
    updated = v.model_copy(deep=True)
    changes = []
    matched = set()
    for t in updated.tracks:
        label = track_label(t, v, page)
        matched.add(label)
        day = page.dates.get(label)
        if not day or day == t.deadline:
            continue
        if v.edition and day.year not in (v.edition - 1, v.edition):
            continue
        if v.kind == "si" and t.deadline and abs((day - t.deadline).days) > 365:
            continue
        changes.append(
            f"{t.name}  {t.deadline or '待定'} → {day}\n{page.evidence.get(label, '')}"
        )
        t.previous = t.deadline if t.deadline and day > t.deadline else None
        t.deadline = day
        t.verification = "extended" if t.previous else "confirmed"
        t.clock = t.zone = None
        t.hint = page.evidence.get(label, "")
    if v.edition:
        for name, day in page.dates.items():
            if name in matched or day.year not in (v.edition - 1, v.edition):
                continue
            changes.append(f"新增 {name}  {day}\n{page.evidence.get(name, '')}")
            updated.tracks.append(
                Track(
                    id=slug(name, f"{v.source}|{v.edition}|{name}"),
                    name=name,
                    verification="confirmed",
                    deadline=day,
                    hint=page.evidence.get(name, ""),
                )
            )
    key = v.tracks[0].id
    if changes:
        updated.checked = date.today()
        evidence = "\n".join(changes)
        if fallback:
            evidence += f"\n备用来源 · {page.url}"
        propose(lib, updated, "截稿日期变更", evidence, v)
    elif not fallback and page.dates and key in lib.inbox and lib.inbox[key].base == v:
        lib.inbox.pop(key)


def interval(days):
    if days < -7:
        return None
    if days < 0:
        return timedelta(days=1)
    if days <= 7:
        return timedelta(hours=6)
    if days <= 30:
        return timedelta(days=1)
    if days <= 90:
        return timedelta(days=3)
    return timedelta(days=7)


def plan(lib, sub, venues, now, force=False):
    """Schedule each edition independently of discovery for the series."""
    periods = {}
    if sub.mode == "annual":
        last = max(
            (v for v in venues.values() if v.subscription == sub.id),
            key=lambda v: v.edition,
            default=None,
        )
        if last and (delay := next_delay(last, now)):
            periods["next"] = delay
    if sub.mode == "journal":
        periods["journal"] = timedelta(days=7)
    if sub.mode == "feed":
        periods["feed"] = timedelta(days=1)
    for key, v in venues.items():
        if v.subscription != sub.id or v.kind in ("journal", "watchlist"):
            continue
        delays = []
        for t in v.tracks:
            stamp = t.instant()
            day = stamp.astimezone(now.tzinfo).date() if stamp else t.deadline
            if day:
                delay = interval((day - now.date()).days)
                if delay:
                    delays.append(delay)
            elif not v.edition or v.edition >= now.year:
                delays.append(timedelta(days=1))
        if delays or force:
            periods["item:" + key] = min(delays, default=timedelta(days=1))
    due = set()
    for slot, delay in periods.items():
        last = lib.attempts.get(sub.id, {}).get(slot)
        if slot != "next" and slot in lib.failures.get(sub.id, {}):
            if slot not in lib.reports.get(sub.id, {}):
                last = None
            delay = min(delay, timedelta(hours=1))
        if force or last is None or now < last or now - last >= delay:
            due.add(slot)
    return due


def track_label(t, v, page):
    name = t.name if t.name in page.dates else category(t.name)
    if len(v.tracks) == 1 and len(page.dates) == 1 and "Regular" in page.dates:
        name = "Regular"
    return name


def stale_dates(v, page):
    return any(
        t.deadline
        and (day := page.dates.get(track_label(t, v, page)))
        and day < t.deadline
        for t in v.tracks
    )


def invalid_dates(v, page):
    if v.edition and (
        page.year != v.edition if page.year else str(v.edition) not in page.text
    ):
        return "未确认对应届次"
    for t in v.tracks:
        day = page.dates.get(track_label(t, v, page))
        if (
            not day
            or (v.edition and day.year not in (v.edition - 1, v.edition))
            or (v.kind == "si" and t.deadline and abs((day - t.deadline).days) > 365)
        ):
            return f"未提取到 {t.name} 投稿日期"
    return ""


def scan(lib, sub, venues, slots):
    items = [v for v in venues.values() if v.subscription == sub.id]
    outcomes = {}
    cache = {}

    def get(url, slot):
        url = str(url)
        if url not in cache:
            try:
                cache[url] = fetch(url)
            except (ValueError, OSError) as exc:
                cache[url] = exc
        page = cache[url]
        if isinstance(page, Exception):
            outcomes[slot] = failure(
                (str(page) or type(page).__name__).splitlines()[0], slot, url
            )
            return None
        outcomes[slot] = Report(status="正常", url=page.url)
        return page

    def check_dates(v, primary, slot):
        problems = []
        urls = dict.fromkeys(str(url) for url in [primary, v.source, *v.fallback_urls])
        for index, url in enumerate(urls):
            page = get(url, slot)
            report = outcomes[slot]
            if page:
                reason = invalid_dates(v, page)
                if reason:
                    report.status = (
                        "等待发布"
                        if not any(t.deadline for t in v.tracks)
                        else "解析异常"
                    )
                    report.detail = reason
                elif index and stale_dates(v, page):
                    report.status = "解析异常"
                    report.detail = "备用日期早于已确认日期，保留原记录，请核对"
                else:
                    report.fallback = bool(index)
                    report.detail = "；".join(problems)
                    compare(lib, v, page, fallback=bool(index))
                    return
            problems.append(f"{url} · {report.status} · {report.detail}")
        report.detail = "；".join(problems)
        report.url = ""

    if sub.mode == "annual":
        if not items or any(v.edition is None for v in items):
            raise ValueError(f"{sub.id} 缺少年度会议记录")
        last = max(items, key=lambda v: v.edition)
        # Check current deadlines independently of the next year's availability.
        for v in items:
            slot = "item:" + v.tracks[0].id
            if slot not in slots:
                continue
            url = str(sub.url) if v is items[0] else str(v.source)
            check_dates(v, url, slot)
        slot = "next"
        if slot in slots:
            target = max(last.edition + 1, date.today().year)
            url = str(sub.url).replace(str(items[0].edition), str(target))
            page = get(url, slot)
            if page and page.year != target:
                link = next(
                    (
                        u
                        for title, u in page.links
                        if str(target) in title
                        and urlsplit(u).hostname == urlsplit(url).hostname
                    ),
                    None,
                )
                if link:
                    page = get(link, slot)
            if (
                page
                and not page.year
                and str(target) in page.text
                and any(d.year == target for d in page.dates.values())
            ):
                page = page.model_copy(update={"year": target})
            if (
                page
                and page.year == target
                and str(target) in (page.title + " " + page.text)
            ):
                title = re.sub(str(last.edition), str(target), last.title)
                if str(target) not in title:
                    title += f" {target}"
                page = page.model_copy(update={"title": title})
                page.dates = {
                    k: d
                    for k, d in page.dates.items()
                    if d.year in (target - 1, target)
                }
                if (
                    len(last.tracks) == 1
                    and category(last.tracks[0].name) == "Workshop"
                    and set(page.dates) == {"Regular"}
                ):
                    page.dates = {"Workshop": page.dates["Regular"]}
                new = project(sub, page, last.kind, target, last.tags)
                if not page.dates:
                    new.tracks = [
                        Track(
                            id=slug(t.name, f"{page.url}|{target}|{t.name}"),
                            name=t.name,
                            verification="pending",
                        )
                        for t in last.tracks
                    ]
                # Keep a single proposal even when a provisional CFP gains new tracks.
                for key, c in list(lib.inbox.items()):
                    if (
                        c.base is None
                        and c.venue.subscription == sub.id
                        and c.venue.edition == target
                    ):
                        del lib.inbox[key]
                propose(
                    lib,
                    new,
                    f"新一届 {target}",
                    "\n".join(page.evidence.values()) or "未提取到截稿日期",
                )
            elif page:
                outcomes[slot] = Report(
                    status="等待发布", detail="未发现已确认的下一届页面", url=page.url
                )
    elif sub.mode == "journal":
        slot = "journal"
        if page := get(sub.url, slot):
            if not page.text.strip():
                outcomes[slot] = Report(
                    status="解析异常", url=page.url, detail="投稿指南为空"
                )
                return outcomes
            current = digest(page.text)
            if lib.fingerprints.get(sub.id, current) != current:
                v = items[0]
                propose(
                    lib,
                    v.model_copy(update={"checked": date.today()}),
                    "投稿指南页面变动",
                    "请打开官网复查。页面排版变化也可能触发提醒。",
                    v,
                )
            lib.fingerprints[sub.id] = current
    else:
        listed = {}
        slot = "feed"
        if sub.mode == "feed" and (page := get(sub.url, slot)):
            if not page.links and not page.issue_dates:
                outcomes[slot] = Report(
                    status="解析异常", detail="未提取到专刊链接", url=page.url
                )
            if "feed" in slots:
                discover(lib, sub, page, venues)
            listed = {norm(url): day for url, day in page.issue_dates.items()}
        for v in items:
            slot = "item:" + v.tracks[0].id
            if v.kind != "si" or slot not in slots:
                continue
            if day := listed.get(norm(v.source)):
                outcomes[slot] = Report(status="正常", url=str(sub.url))
                compare(
                    lib,
                    v,
                    Page(
                        url=str(v.source),
                        title=v.title,
                        text="",
                        dates={"Regular": day},
                        evidence={"Regular": f"{sub.url} · {day}"},
                    ),
                )
            else:
                check_dates(v, v.source, slot)
    return {k: r for k, r in outcomes.items() if k in slots}


def jobs(key=None, force=False):
    lib = library()
    sources, venues = catalog(lib)
    if key and key not in sources:
        raise ValueError("未知订阅")
    if key in lib.paused:
        raise ValueError("订阅已暂停")
    now = datetime.now().astimezone()
    tasks = []
    for sub in sources.values():
        if sub.id in lib.paused or (key and key != sub.id):
            continue
        if slots := plan(lib, sub, venues, now, force):
            tasks.append((lib, sub, venues, slots))
    return tasks


def inspect_source(task):
    base, sub, venues, slots = task
    copy = base.model_copy(deep=True)
    try:
        outcomes = scan(copy, sub, venues, slots)
    except (ValueError, OSError) as exc:
        copy = base
        outcomes = {slot: Report(status="解析异常", detail=str(exc)) for slot in slots}
    return copy, outcomes


def pending(lib, sid):
    return {k: c for k, c in lib.inbox.items() if c.venue.subscription == sid}


def apply_result(task, result):
    """Merge on the UI thread. Never overwrite decisions made during a fetch."""
    base, sub, _, slots = task
    sid = sub.id
    scanned, outcomes = result
    lib = library()
    if (
        sid in lib.paused
        or pending(lib, sid) != pending(base, sid)
        or lib.attempts.get(sid) != base.attempts.get(sid)
    ):
        return "订阅或审核状态已变更，跳过本次结果"
    now = datetime.now().astimezone()
    states = reports(lib, sid)
    for slot, outcome in outcomes.items():
        lib.attempts.setdefault(sid, {})[slot] = now
        states[slot] = outcome
        if outcome.status == "正常":
            lib.successes.setdefault(sid, {})[slot] = now
    lib.reports[sid] = states
    lib.failures[sid] = {slot: r.detail for slot, r in states.items() if r.failed}
    lib.checks[sid] = (
        fmt(now)
        + " "
        + " | ".join(
            f"{slot} {r.status} {'备用来源 ' if r.fallback else ''}{r.url} {r.detail}"
            for slot, r in outcomes.items()
        )
    )
    if sid in scanned.fingerprints:
        lib.fingerprints[sid] = scanned.fingerprints[sid]
    for k in pending(lib, sid):
        lib.inbox.pop(k)
    lib.inbox.update(pending(scanned, sid))
    store_library(lib)
    return lib.checks[sid]


def update(key=None):
    tasks = jobs(key, force=True)
    with ThreadPoolExecutor(4) as pool:
        return {
            task[1].id: apply_result(task, result)
            for task, result in zip(tasks, pool.map(inspect_source, tasks), strict=True)
        }
