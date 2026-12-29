import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fake_claude import FakeClaude, asks_for_sky, gives_verdict
from fastapi.testclient import TestClient

from ufo_sighting_detective.web import (
    DailyLimit,
    SiteLimitReached,
    VisitorLimitReached,
    app_from_settings,
    create_app,
    examples,
    sky_map,
    visitor_id,
)

EVALS = Path(__file__).parent.parent / "evals"
REPORT = {"report": "A bright light over Paris at 6:43 AM on December 26, 2026"}


@pytest.fixture
def site(tmp_path):
    def build(*replies, **limits):
        claude = FakeClaude(*replies)
        app = create_app(claude.client, usage=tmp_path / "usage.db", **limits)
        return TestClient(app), claude

    return build


def steps(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_streams_each_step(site):
    page, _ = site(asks_for_sky(), gives_verdict(object="Venus"))
    sky, verdict = steps(page.post("/api/investigate", json=REPORT))
    assert sky["type"] == "sky"
    assert "Venus" in [o["name"] for o in sky["sky"]["objects"]]
    assert verdict["verdict"]["object"] == "Venus"


def test_daily_limit_stops_before_claude_is_asked(site):
    page, claude = site(asks_for_sky(), gives_verdict(object="Venus"), limit=1)
    assert page.post("/api/investigate", json=REPORT).status_code == 200
    asked = len(claude.requests)
    blocked = page.post("/api/investigate", json=REPORT)
    assert blocked.status_code == 429
    assert "used up" in blocked.json()["detail"]
    assert len(claude.requests) == asked


@pytest.mark.parametrize("report", ["", "   ", "x" * 2_001])
def test_bad_reports_are_free(site, report):
    page, claude = site(asks_for_sky(), gives_verdict(object="Venus"), limit=1)
    assert page.post("/api/investigate", json={"report": report}).status_code == 422
    assert claude.requests == []
    assert page.post("/api/investigate", json=REPORT).status_code == 200


@pytest.fixture(params=["file", "postgres"])
def database(request, tmp_path):
    """An empty database, with Postgres only if TEST_DATABASE_URL points at a spare one"""
    if request.param == "file":
        yield tmp_path / "usage.db"
        return
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL isn't set")
    # Each test gets its own corner, so nothing already in there is touched
    schema = f"test_{uuid4().hex}"
    with psycopg.connect(url, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {schema}")
        yield psycopg.conninfo.make_conninfo(url, options=f"-c search_path={schema}")
        db.execute(f"DROP SCHEMA {schema} CASCADE")


def test_daily_limit_survives_a_restart(database):
    DailyLimit(database, 1, 5).take("ann")
    with pytest.raises(SiteLimitReached):
        DailyLimit(database, 1, 5).take("bob")


def test_a_limit_of_zero_turns_reports_off(database):
    with pytest.raises(SiteLimitReached):
        DailyLimit(database, 0, 5).take("ann")


def test_one_visitor_cannot_use_up_the_site(database):
    daily = DailyLimit(database, 3, 2)
    daily.take("ann")
    daily.take("ann")
    # Being turned away shouldn't eat into what's left for everyone else
    for _ in range(3):
        with pytest.raises(VisitorLimitReached):
            daily.take("ann")
    daily.take("bob")
    with pytest.raises(SiteLimitReached):
        daily.take("cat")


def test_simultaneous_requests_stay_under_the_limits(database):
    daily = DailyLimit(database, 5, 3)

    def attempt(n):
        try:
            daily.take(f"visitor {n % 2}")
        except (SiteLimitReached, VisitorLimitReached):
            return 0
        return 1

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(40))) == 5


def test_old_addresses_are_forgotten(database):
    daily = DailyLimit(database, 5, 1)
    daily.take("ann")
    with daily.locked() as run:
        run("UPDATE visitors SET day = '2000-01-01'")
    daily.take("ann")
    with daily.locked() as run:
        assert run("SELECT count(*) FROM visitors").fetchone()[0] == 1


def test_no_counting_means_no_spending():
    claude = FakeClaude(asks_for_sky(), gives_verdict(object="Venus"))
    page = TestClient(create_app(claude.client, usage="postgresql://nobody@127.0.0.1:1/none"))
    assert page.post("/api/investigate", json=REPORT).status_code == 503
    assert claude.requests == []
    assert len(page.get("/api/examples").json()) == 4


def test_vercel_tells_visitors_apart_by_forwarded_address(site):
    page, _ = site(
        asks_for_sky(),
        gives_verdict(object="Venus"),
        asks_for_sky(),
        gives_verdict(object="Venus"),
        visitor_limit=1,
        behind_proxy=True,
    )
    codes = [
        page.post("/api/investigate", json=REPORT, headers={"X-Forwarded-For": host}).status_code
        for host in ("203.0.113.7", "203.0.113.7", "203.0.113.8")
    ]
    assert codes == [200, 429, 200]


def test_vercel_without_a_database_only_shows_examples(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    page = TestClient(app_from_settings())
    assert page.post("/api/investigate", json=REPORT).status_code == 503
    assert len(page.get("/api/examples").json()) == 4


def test_visitor_limit_stops_before_claude_is_asked(site):
    page, claude = site(asks_for_sky(), gives_verdict(object="Venus"), visitor_limit=1)
    assert page.post("/api/investigate", json=REPORT).status_code == 200
    asked = len(claude.requests)
    # Making up a forwarded address shouldn't get you a fresh start
    blocked = page.post("/api/investigate", json=REPORT, headers={"X-Forwarded-For": "9.9.9.9"})
    assert blocked.status_code == 429
    assert "You've used all" in blocked.json()["detail"]
    assert len(claude.requests) == asked


@pytest.mark.parametrize(
    ("host", "visitor"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("testclient", "testclient"),
    ],
)
def test_visitors_are_told_apart(host, visitor):
    assert visitor_id(host) == visitor


@pytest.mark.parametrize(
    ("status", "text"), [(401, "API key isn't working"), (429, "Too many"), (500, "went wrong")]
)
def test_errors_are_explained_without_details(site, status, text):
    page, _ = site(status)
    [error] = steps(page.post("/api/investigate", json=REPORT))
    assert error["type"] == "error"
    assert text in error["message"]
    assert "fake error" not in error["message"]


def test_examples_work_without_a_key(tmp_path):
    page = TestClient(create_app(None, usage=tmp_path / "usage.db"))
    assert len(page.get("/api/examples").json()) == 4
    assert page.post("/api/investigate", json=REPORT).status_code == 503


def test_examples_match_the_saved_test_results():
    results = json.loads((EVALS / "results" / "claude-haiku-5-5-blue_book_2.json").read_text())
    cases = json.loads((EVALS / "blue_book_2.json").read_text())
    for example in examples():
        [result] = [r for r in results if r["id"] == example["id"]]
        [case] = [c for c in cases if c["id"] == example["id"]]
        assert example["verdict"] == {key: result[key] for key in example["verdict"]}
        assert (example["report"], example["air_force"]) == (case["report"], case["expected"])


def test_map_says_when_something_was_not_up_at_the_exact_time():
    # Venus had dropped too low by 8:55 PM, so the map shows it a bit earlier
    [smyrna] = [e for e in examples() if "Smyrna" in e["title"]]
    objects = {o["name"]: o for o in smyrna["skies"][0]["objects"]}
    assert objects["Venus"]["shown_at"] == "1948-03-07 20:43"
    assert objects["Mars"]["shown_at"] is None


def test_map_lists_each_object_once():
    # Over a full day Venus sets and comes back up
    asked = {
        "latitude": 48.8566,
        "longitude": 2.3522,
        "local_time": "2026-12-26 12:00",
        "timezone": "Europe/Paris",
        "margin_minutes": 720,
    }
    names = [o["name"] for o in sky_map(asked)["objects"]]
    assert len(names) == len(set(names))
