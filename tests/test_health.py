from datetime import UTC, date, datetime, timedelta

import pytest

from paperradar import subscriptions as subs
from paperradar.core import catalog, library, load
from paperradar.fetch import Page, parse
from paperradar.health import describe, failure, next_delay, summary


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERRADAR_STATE", str(tmp_path / "test.json"))
    monkeypatch.delenv("PAPERRADAR_DATA", raising=False)


@pytest.mark.parametrize(
    "reason,expected",
    [
        ("403 Forbidden", "访问受限"),
        ("401 Unauthorized", "访问受限"),
        ("timed out", "网络异常"),
        ("解析失败", "解析异常"),
    ],
)
def test_failure(reason, expected):
    assert failure(reason, "item:x").status == expected


@pytest.mark.parametrize(
    "reason",
    [
        "404 Not Found",
        "getaddrinfo failed",
        "401 Unauthorized",
        "nodename nor servname provided",
    ],
)
def test_predicted_site(reason):
    assert failure(reason, "next").status == "等待发布"
    lib = library()
    lib.failures["icc"] = {"next": reason}
    assert not summary(lib, "icc", [])[1]


def test_discovery_phases():
    v = load()["nano-paper-2027"].venue

    def delay(month, day):
        return next_delay(v, datetime(2027, month, day, tzinfo=UTC))

    assert delay(3, 1) is None
    assert delay(4, 1) is None
    assert delay(4, 2) == timedelta(days=30)
    assert delay(7, 3) == timedelta(days=14)
    assert delay(12, 1) == timedelta(days=7)
    assert (
        next_delay(load()["wcsp-2027"].venue, datetime(2027, 8, 1, tzinfo=UTC)) is None
    )


def test_fallback_and_last_success(monkeypatch):
    source, venues = catalog(library())
    venue = venues["isit-2027"]
    primary = str(venue.source)
    backup = str(venue.fallback_urls[0])
    calls = []

    def fake(url):
        calls.append(url)
        if url == primary:
            raise ValueError("403 Forbidden")
        return Page(
            url=url,
            title="ISIT",
            year=2027,
            text="",
            dates={"Regular": date(2027, 1, 20)},
        )

    monkeypatch.setattr(subs, "fetch", fake)
    task = (library(), source["isit"], venues, {"item:isit-2027"})
    subs.apply_result(task, subs.inspect_source(task))
    lib = library()
    assert calls == [primary, backup]
    assert not lib.failures["isit"]
    assert backup in lib.inbox["isit-2027"].evidence
    assert backup in describe(lib, source["isit"], [venue])
    assert load()["isit-2027"].track.deadline == date(2027, 1, 15)
    success = lib.successes["isit"]["item:isit-2027"]

    def offline(url):
        raise ValueError("timeout")

    monkeypatch.setattr(subs, "fetch", offline)
    task = (lib, *task[1:])
    subs.apply_result(task, subs.inspect_source(task))
    after = library()
    assert after.successes["isit"]["item:isit-2027"] == success
    assert after.attempts["isit"]["item:isit-2027"] > success
    assert summary(after, "isit", [venue]) == ("网络异常", True)
    assert lib.inbox == after.inbox


def test_parse_failure_and_obsolete_backup(monkeypatch):
    lib = library()
    sources, venues = catalog(lib)
    venue = venues["isit-2027"]

    def fake(url):
        return Page(
            url=url,
            title="ISIT",
            year=2027,
            text="",
            dates={} if url == str(venue.source) else {"Regular": date(2027, 1, 10)},
        )

    monkeypatch.setattr(subs, "fetch", fake)
    status = subs.scan(lib, sources["isit"], venues, {"item:isit-2027"})[
        "item:isit-2027"
    ]
    assert status.status == "解析异常" and "早于" in status.detail
    assert not lib.inbox


def test_no_fallback_if_primary_matches(monkeypatch):
    lib = library()
    sources, venues = catalog(lib)

    def fake(url):
        assert url == str(venues["isit-2027"].source)
        return Page(
            url=url,
            title="ISIT",
            year=2027,
            text="",
            dates={"Regular": date(2027, 1, 15)},
        )

    monkeypatch.setattr(subs, "fetch", fake)
    assert (
        subs.scan(lib, sources["isit"], venues, {"item:isit-2027"})[
            "item:isit-2027"
        ].status
        == "正常"
    )


def test_table_dates():
    page = parse(
        "https://example.org/2027",
        b"<title>NANO 2027</title><p>Submission category Deadline Decision</p><p>4-pages Papers 20 Feb 2027 20 March 2027</p><p>1-page Abstract 1 April 2027 30 April 2027</p>",
    )
    assert page.dates == {"Regular": date(2027, 2, 20), "Abstract": date(2027, 4, 1)}
