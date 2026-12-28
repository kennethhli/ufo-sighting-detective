import json
from pathlib import Path

import pytest
from fake_claude import FakeClaude, asks_for_sky, gives_verdict
from fastapi.testclient import TestClient

from ufo_sighting_detective.web import DailyLimit, create_app, examples, sky_map

EVALS = Path(__file__).parent.parent / "evals"
REPORT = {"report": "A bright light over Paris at 6:43 AM on December 26, 2026"}


@pytest.fixture
def site(tmp_path):
    def build(*replies, limit=5):
        claude = FakeClaude(*replies)
        app = create_app(claude.client, usage=tmp_path / "usage.db", limit=limit)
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


def test_daily_limit_survives_a_restart(tmp_path):
    assert DailyLimit(tmp_path / "usage.db", 1).take()
    assert not DailyLimit(tmp_path / "usage.db", 1).take()
    assert not DailyLimit(tmp_path / "other.db", 0).take()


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
