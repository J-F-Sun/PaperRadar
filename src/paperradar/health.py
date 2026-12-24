"""Per-source check outcomes, including read-only interpretation of v0.4.0 checks."""

import re
from datetime import datetime, timedelta

from .core import Report


def failure(reason, slot, url=""):
    if re.search(r"\b(401|403)\b|站点要求验证", reason):
        kind = "访问受限"
    elif re.search(r"\b(404|410)\b|解析失败|未提取|超过 6 MB", reason):
        kind = "解析异常"
    else:
        kind = "网络异常"
    if slot == "next" and re.search(
        r"\b(401|403|404|410)\b|nodename nor servname|Name or service not known|getaddrinfo failed",
        reason,
        re.I,
    ):
        return Report(
            status="等待发布", detail="预测的下一届网址尚未确认 · " + reason, url=url
        )
    return Report(status=kind, detail=reason, url=url)


def next_delay(venue, now):
    """Use the last track's local date. Unknown editions fall back to calendar year."""
    today = now.date()
    days = []
    for track in venue.tracks:
        stamp = track.instant()
        if stamp:
            days.append(stamp.astimezone(now.tzinfo).date())
        elif track.deadline:
            days.append(track.deadline)
    if days and today <= max(days):
        return None
    if len(days) < len(venue.tracks):
        if venue.event_end and today <= venue.event_end:
            return None
        if not venue.event_end and today.year <= venue.edition:
            return None
    # Estimate next CFP season from the previous year's submission window.
    if days and today >= min(days) + timedelta(days=275):
        return timedelta(days=7)
    if venue.event_end and today > venue.event_end:
        return timedelta(days=14)
    return timedelta(days=30)


def reports(lib, sid):
    result = dict(lib.reports.get(sid, {}))
    for slot, reason in lib.failures.get(sid, {}).items():
        if slot not in result:
            result[slot] = failure(reason, slot)
    return result


def summary(lib, sid, items):
    states = reports(lib, sid)
    annual = [v for v in items if v.edition]
    if (
        annual
        and next_delay(
            max(annual, key=lambda v: v.edition), datetime.now().astimezone()
        )
        is None
    ):
        states.pop("next", None)
    for slot, r in states.items():
        if r.failed:
            return (
                "仅下届 · "
                if slot == "next"
                and not any(a.failed for k, a in states.items() if k != "next")
                else ""
            ) + r.status, True
    if any(r.fallback and r.status == "正常" for r in states.values()):
        return "正常（备用来源）", False
    if any(r.status == "等待发布" for r in states.values()):
        return "等待发布", False
    return ("正常" if states else "等待检查"), False


def fmt(stamp):
    return stamp.astimezone().strftime("%Y-%m-%d %H:%M") if stamp else "暂无记录"


def describe(lib, sub, items):
    sid = sub.id
    states = reports(lib, sid)
    attempts = lib.attempts.get(sid, {})
    successes = lib.successes.get(sid, {})
    lines = [f"{sid} · {sub.url}"]
    labels = {"feed": "专刊列表", "journal": "投稿指南"}
    labels.update(
        {
            "item:" + v.tracks[0].id: v.tracks[0].id
            for v in items
            if v.kind not in ("watchlist", "journal")
        }
    )
    if sub.mode == "annual" and items:
        last = max(items, key=lambda v: v.edition)
        delay = next_delay(last, datetime.now().astimezone())
        if delay is None:
            lines.append("下一届 · 尚未到检查时间")
        else:
            labels["next"] = f"下一届 · 每 {delay.days} 天"
    for slot, label in labels.items():
        if slot not in attempts and slot not in states and slot != "next":
            continue
        report = states.get(slot)
        status = report.status if report else "等待检查"
        if report and report.fallback:
            status += "（备用来源）"
        lines.append(f"{label} · {status}")
        lines.append(
            f"最近检查 {fmt(attempts.get(slot))} · 上次成功 {fmt(successes.get(slot))}"
        )
        if report and report.url:
            lines.append(report.url)
        if report and report.detail:
            lines.append(report.detail)
    if not attempts:
        lines.append("上次成功 暂无记录")
    return "\n".join(lines)
