"""Extract reviewable submission dates from public CFP pages."""

import ipaddress
import re
import socket
from datetime import date, datetime
from io import BytesIO
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import HttpUrl

from .core import Model

MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
DATE = re.compile(
    rf"\b(?:20\d\d[-/.年]\d{{1,2}}[-/.月]\d{{1,2}}日?|{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+20\d\d|\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH},?\s+20\d\d)\b",
    re.I,
)
LABEL = re.compile(
    r"submit|submission|deadline|papers? due|manuscript due|abstract due|截稿|投稿截止",
    re.I,
)
IGNORE = re.compile(
    r"notifi|acceptance|registration|proposal|camera.?ready|revision|revised|review|final paper|publication|opening|opens|录用|终稿",
    re.I,
)


class Page(Model):
    url: str
    title: str
    text: str
    dates: dict[str, date] = {}
    issue_dates: dict[str, date] = {}
    links: list[tuple[str, str]] = []
    evidence: dict[str, str] = {}
    mode: str = "annual"
    year: int | None = None


def parse_date(value):
    value = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", value, flags=re.I)
    value = re.sub(r"([a-zA-Z]{3})[a-zA-Z]*", r"\1", value)
    value = " ".join(re.sub(r"[,./年月日-]", " ", value).split())
    for fmt in ("%Y %m %d", "%d %b %Y", "%b %d %Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return None


def category(label):
    for pattern, name in [
        ("abstract|摘要", "Abstract"),
        ("letter", "Letter"),
        ("workshop", "Workshop"),
        ("work.in.progress|wip", "WiP"),
        ("short paper", "Short"),
    ]:
        if re.search(pattern, label, re.I):
            return name
    return "Regular"


def extract(page):
    lines = [x.strip() for x in page.text.splitlines() if x.strip()]
    years = re.findall(r"20\d\d", page.title) or re.findall(
        r"20\d\d", urlsplit(page.url).netloc + urlsplit(page.url).path
    )
    if years:
        page.year = int(years[0])
    elif match := re.search(
        r"(?:workshop|conference|molcom)[^\n]{0,60}?\b(20\d\d)\b", page.text, re.I
    ):
        page.year = int(match[1])
    for i, line in enumerate(lines):
        # In CFP tables the second date is the decision, not an extension.
        if re.match(r"^\W*\d+[- ]pages?\s+(papers?|abstracts?)\b", line, re.I) and any(
            re.search(r"submission category.*deadline.*decision", header, re.I)
            for header in lines[max(0, i - 4) : i]
        ):
            if match := DATE.search(line):
                line = "Submission deadline " + line[: match.end()]
        if len(line) > 500 or IGNORE.search(line) or not LABEL.search(line):
            continue
        if not DATE.search(line) and i + 1 < len(lines) and DATE.match(lines[i + 1]):
            line += " " + lines[i + 1]
        dates = [parse_date(m.group()) for m in DATE.finditer(line)]
        if len(dates) != 1 or not dates[0]:
            continue
        if page.year and dates[0].year not in (page.year - 1, page.year):
            continue
        name = category(line)
        if name in page.dates and page.dates[name] != dates[0]:
            page.evidence[name] += " / " + line
            page.dates[name] = min(page.dates[name], dates[0])
        else:
            page.dates[name] = dates[0]
            page.evidence[name] = line
    if page.links and (
        re.search("special issues|/cfp/?$", page.title + " " + page.url, re.I)
        or len([u for _, u in page.links if "/cfp/" in u]) > 1
    ):
        page.mode = "feed"
    elif re.search(r"special issue|/cfp/[^/?]+", page.title + " " + page.url, re.I):
        page.mode = "single"
    elif re.search("journal|transactions", page.title, re.I):
        page.mode = "journal"
    return page


def parse(url, body):
    if body.startswith(b"%PDF"):
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(body))
        text = "\n".join(p.extract_text() for p in reader.pages[:8])
        return extract(
            Page(url=url, title=next(iter(text.strip().splitlines()), url), text=text)
        )
    soup = BeautifulSoup(body, "html.parser")
    for tag in soup.select("script,style,nav,footer,del,s,strike,noscript"):
        tag.decompose()
    heading = soup.title or soup.find("h1")
    title = heading.get_text(" ", strip=True) if heading else urlsplit(url).hostname
    if re.search(r"just a moment|access denied|captcha|404 not found", title, re.I):
        raise ValueError("站点要求验证或页面不可用")
    content = soup.find("main") or soup
    links = []
    issue_dates = {}
    for a in content.select("a[href]"):
        href = urldefrag(urljoin(url, a["href"])).url
        label = a.get_text(" ", strip=True)
        row = a.find_parent("tr")
        if row:
            description = row.get_text(" ", strip=True)
            if re.search(r"\bclosed\b", description, re.I):
                continue
            deadline_cell = row.find_all(["td", "th"])
            if deadline_cell:
                matches = DATE.findall(deadline_cell[-1].get_text(" ", strip=True))
                if len(matches) == 1 and (deadline := parse_date(matches[0])):
                    issue_dates[href] = deadline
        if (
            label
            and href.rstrip("/") != url.rstrip("/")
            and urlsplit(href).scheme in ("https", "http")
        ):
            if re.search(
                r"/cfp/|special.issue|call.for.papers|/si/|20\d\d",
                href + " " + label,
                re.I,
            ) or a.find_parent("tr"):
                links.append((label, href))
    for tr in content.select("tr"):
        tr.replace_with("\n" + tr.get_text(" ", strip=True) + "\n")
    for tag in content.select("br,p,li,h1,h2,h3,h4,div,section"):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = "\n".join(
        " ".join(s.split()) for s in content.get_text(" ").splitlines() if s.strip()
    )
    return extract(
        Page(
            url=url,
            title=title,
            text=text,
            links=list(dict.fromkeys(links)),
            issue_dates=issue_dates,
        )
    )


def public_url(url):
    u = HttpUrl(url)
    if u.username or u.password or u.port not in (80, 443):
        raise ValueError("仅支持无凭据的公开网页及标准端口")
    for addr in socket.getaddrinfo(u.host.strip("[]"), u.port, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(addr[4][0]).is_global:
            raise ValueError("仅支持公开网络地址")
    return str(u)


def _download(url, connect_timeout):
    try:
        with httpx.Client(
            timeout=httpx.Timeout(35, connect=connect_timeout),
            trust_env=False,
            headers={"User-Agent": "PaperRadar/0.2 (personal CFP tracker)"},
        ) as client:
            for _ in range(5):
                url = public_url(url)
                with client.stream("GET", url) as response:
                    if response.is_redirect and "location" in response.headers:
                        url = urljoin(url, response.headers["location"])
                        continue
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes(65536):
                        body.extend(chunk)
                        if len(body) > 6_000_000:
                            raise ValueError("页面超过 6 MB")
                    try:
                        return parse(url, bytes(body))
                    except Exception as exc:
                        raise ValueError(f"解析失败 {exc}") from exc
        raise ValueError("重定向过多")
    except httpx.TimeoutException:
        raise
    except Exception as exc:
        raise ValueError(f"读取失败 {exc}") from exc


def fetch(url):
    for attempt, timeout in enumerate((25, 30)):
        try:
            return _download(url, timeout)
        except (httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
            if attempt:
                stage = "连接" if isinstance(exc, httpx.ConnectTimeout) else "下载"
                raise ValueError(f"读取失败：{stage}超时，已重试一次") from exc
        except httpx.TimeoutException as exc:
            raise ValueError("读取失败：请求超时") from exc


def event_hint(url):
    """Only prefill the event name and edition from a ComSoc event slug."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.hostname not in ("www.comsoc.org", "comsoc.org"):
        return None
    match = re.fullmatch(
        r"/conferences-events/([a-zA-Z0-9-]+)-(20[0-9]{2})/?", parts.path
    )
    if not match:
        return None
    title = match[1].replace("-", " ").title().replace("Ieee ", "IEEE ")
    return f"{title} {match[2]}", match[2]


async def network_call(function, *args):
    """Only run read-only network work here. Closing the TUI must not wait for HTTP."""
    import asyncio
    from concurrent.futures import Future
    from threading import Thread

    result = Future()

    def run():
        if not result.set_running_or_notify_cancel():
            return
        try:
            result.set_result(function(*args))
        except Exception as exc:
            result.set_exception(exc)

    Thread(target=run, daemon=True).start()
    return await asyncio.wrap_future(result)
