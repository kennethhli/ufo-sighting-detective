import json
from pathlib import Path

import pytest
from fake_claude import FakeClaude, asks_for_sky, gives_verdict, message

from ufo_sighting_detective import load_tles
from ufo_sighting_detective.detective import MAX_TURNS, Detective, DetectiveError
from ufo_sighting_detective.detective_cli import main

TLE = Path(__file__).parent / "fixtures" / "iss_2026-12-25.tle"
REPORT = "A bright silent light crossed the whole sky over Paris at 6:43 AM on December 26, 2026"


def detective(claude, **options):
    return Detective(claude.client, satellites=load_tles(TLE), **options)


def test_solves_a_case():
    claude = FakeClaude(asks_for_sky(), gives_verdict())
    case = detective(claude).solve(REPORT)
    assert case.verdict.object == "ISS (ZARYA)"
    assert len(case.checks) == 1
    assert REPORT in claude.requests[0]["messages"][0]["content"]


def test_claude_gets_real_sky_results():
    claude = FakeClaude(asks_for_sky(), gives_verdict())
    detective(claude).solve(REPORT)
    result = claude.tool_result()
    assert result["tool_use_id"] == "toolu_fake"
    found = json.loads(result["content"])
    [station] = found["satellites"]["passes"]
    assert station["name"] == "ISS (ZARYA)"
    assert station["direction"] == "NW to E"
    assert station["start_altitude_degrees"] > 70
    assert "came out of Earth's shadow" in station["beginning"]
    assert station["start"].startswith("2026-12-26 06:41")
    assert "Venus" in [s["name"] for s in found["moon_and_planets"]]
    assert found["sun_altitude_degrees"] < -6


def test_keeps_the_whole_conversation():
    claude = FakeClaude(asks_for_sky(), gives_verdict())
    detective(claude).solve(REPORT)
    first, second = (r["messages"] for r in claude.requests)
    assert second[: len(first)] == first
    assert [m["role"] for m in second] == ["user", "assistant", "user"]


@pytest.mark.parametrize(
    ("mistake", "problem"),
    [
        ({"timezone": "Mars/Crater"}, "Unknown time zone"),
        ({"local_time": "around dinner"}, "around dinner"),
        ({"latitude": 200}, "Latitude"),
        ({"margin_minutes": 5000}, "24 hours"),
        ({"margin_minutes": 1e300}, "out of range"),
        ({"surprise": 1}, "surprise"),
        ({"name": "launch_missiles"}, "no tool named"),
    ],
)
def test_claude_can_recover_from_a_bad_call(mistake, problem):
    claude = FakeClaude(asks_for_sky(**mistake), asks_for_sky(), gives_verdict())
    case = detective(claude).solve(REPORT)
    failed = claude.tool_result(1)
    assert failed["is_error"] is True
    assert problem in failed["content"]
    assert len(case.checks) == 1


@pytest.mark.parametrize(
    ("bad", "problem"),
    [
        ({"object": "Jupiter 2"}, "wasn't in the sky checks"),
        ({"object": None}, "wasn't in the sky checks"),
        ({"confidence": 150}, "expected format"),
        ({"verdict": "aliens"}, "expected format"),
        ({"verdict": "unexplained"}, "object must be null"),
        ({"verdict": "unchecked"}, "must be one of"),
        ({"verdict": "unchecked", "object": None}, "must be one of"),
    ],
)
def test_rejects_verdicts_that_dont_add_up(bad, problem):
    claude = FakeClaude(asks_for_sky(), gives_verdict(**bad), gives_verdict())
    case = detective(claude).solve(REPORT)
    assert problem in claude.requests[-1]["messages"][-1]["content"]
    assert case.verdict.object == "ISS (ZARYA)"


def test_can_name_a_star_that_was_up():
    claude = FakeClaude(asks_for_sky(), gives_verdict(object="Arcturus"), gives_verdict())
    found = detective(claude).solve(REPORT)
    stars = json.loads(claude.tool_result(1)["content"])["bright_stars"]
    assert "Arcturus" in [s["name"] for s in stars]
    assert found.verdict.object == "Arcturus"
    assert len(claude.requests) == 2


def test_cannot_name_a_star_that_was_down():
    # Canopus never rises in Paris
    claude = FakeClaude(asks_for_sky(), gives_verdict(object="Canopus"), gives_verdict())
    assert detective(claude).solve(REPORT).verdict.object == "ISS (ZARYA)"


def test_cannot_name_an_object_without_checking():
    claude = FakeClaude(gives_verdict(), asks_for_sky(), gives_verdict())
    case = detective(claude).solve(REPORT)
    assert "found: nothing" in claude.requests[1]["messages"][-1]["content"]
    assert len(case.checks) == 1


@pytest.mark.parametrize(("verdict", "thing"), [("unexplained", None), ("unchecked", "aircraft")])
def test_must_check_the_sky_before_giving_up_on_it(verdict, thing):
    answer = gives_verdict(verdict=verdict, object=thing)
    claude = FakeClaude(answer, asks_for_sky(), answer)
    case = detective(claude).solve(REPORT)
    assert case.verdict.verdict == verdict
    assert len(case.checks) == 1


def test_vague_reports_need_no_sky_check():
    claude = FakeClaude(gives_verdict(verdict="not_enough_information", object=None))
    case = detective(claude).solve("saw a light once")
    assert case.checks == []


def test_says_when_satellites_were_not_checked():
    claude = FakeClaude(asks_for_sky(), gives_verdict(object="Venus"))
    Detective(claude.client).solve(REPORT)
    assert json.loads(claude.tool_result()["content"])["satellites"]["checked"] is False


def test_outdated_orbits_count_as_not_checked():
    claude = FakeClaude(
        asks_for_sky(local_time="2020-12-21 17:45"), gives_verdict(object="Jupiter")
    )
    detective(claude).solve(REPORT)
    assert json.loads(claude.tool_result()["content"])["satellites"]["checked"] is False


def test_long_satellite_lists_are_trimmed_openly():
    claude = FakeClaude(asks_for_sky(), gives_verdict())
    Detective(claude.client, satellites=load_tles(TLE) * 50).solve(REPORT)
    satellites = json.loads(claude.tool_result()["content"])["satellites"]
    assert (len(satellites["passes"]), satellites["passes_found"]) == (30, 50)
    assert satellites["passes_not_listed"] == 20


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_stops_if_claude_is_cut_off(reason):
    # There's a tool call in here, but it might be half finished so it shouldn't run
    claude = FakeClaude({**asks_for_sky(), "stop_reason": reason})
    with pytest.raises(DetectiveError, match=reason):
        detective(claude).solve(REPORT)
    assert len(claude.requests) == 1


def test_gives_up_instead_of_looping_forever():
    claude = FakeClaude(*[asks_for_sky()] * MAX_TURNS)
    with pytest.raises(DetectiveError, match="No usable verdict"):
        detective(claude).solve(REPORT)
    assert len(claude.requests) == MAX_TURNS


@pytest.mark.parametrize(
    ("model", "cost"),
    [("claude-haiku-5-5", 0.0004), ("claude-sonnet-5-6", 0.008), ("claude-opus-5-6", 0.016)],
)
def test_adds_up_the_cost(model, cost):
    # Two turns, each with 1,000 tokens in and 200 out
    claude = FakeClaude(asks_for_sky(), gives_verdict())
    case = detective(claude, model=model).solve(REPORT)
    assert case.cost == pytest.approx(cost)
    assert claude.requests[0]["model"] == model


@pytest.mark.parametrize("report", ["", "  \n", "x" * 20_001])
def test_rejects_unusable_reports_for_free(report):
    claude = FakeClaude()
    with pytest.raises(ValueError):
        detective(claude).solve(report)
    assert claude.requests == []


def test_message_without_text_is_not_a_verdict():
    claude = FakeClaude(asks_for_sky(), message([], "end_turn"), gives_verdict())
    assert detective(claude).solve(REPORT).verdict.confidence == 95


def test_command_prints_the_verdict(capsys):
    claude = FakeClaude(asks_for_sky(), gives_verdict())
    main([REPORT, "--tle", str(TLE)], client=claude.client)
    output = capsys.readouterr().out
    assert "Probably ISS (ZARYA) (95% confident)" in output
    assert "Venus: Planets don't cross" in output
    assert "1 sky check, claude-haiku-5-5, $0.0004" in output
    assert "not checked" not in output


def test_command_is_clear_that_a_guess_was_not_checked(capsys):
    claude = FakeClaude(asks_for_sky(), gives_verdict(verdict="unchecked", object="aircraft"))
    main([REPORT, "--tle", str(TLE)], client=claude.client)
    output = capsys.readouterr().out
    assert "Nothing we checked fits, best guess: aircraft" in output
    assert "Probably" not in output


def test_command_skips_confidence_when_there_was_nothing_to_check(capsys):
    claude = FakeClaude(gives_verdict(verdict="not_enough_information", object=None))
    main(["saw a light once"], client=claude.client)
    output = capsys.readouterr().out
    assert output.startswith("Not enough information\n")
    assert "confident" not in output


def test_command_warns_when_satellites_were_skipped(capsys):
    claude = FakeClaude(asks_for_sky(), gives_verdict(object="Venus"))
    main([REPORT], client=claude.client)
    assert "Satellites were not checked" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("status", "text"), [(401, "API key"), (429, "Too many"), (500, "returned an error")]
)
def test_command_explains_api_errors(status, text):
    with pytest.raises(SystemExit, match=text):
        main([REPORT], client=FakeClaude(status).client)


def test_command_explains_a_missing_key(monkeypatch, tmp_path):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="No API key"):
        main([REPORT])


@pytest.mark.parametrize(
    ("zone", "clock", "mercury"),
    [
        ("America/Chicago", "CDT (-05:00 from UTC)", True),
        ("UTC-6", "UTC-06:00 (-06:00 from UTC)", False),
    ],
)
def test_standard_time_in_summer_is_an_hour_later(zone, clock, mercury):
    # Mercury set in Texas between 9 PM daylight time and 9 PM standard time
    claude = FakeClaude(
        asks_for_sky(
            latitude=31.13,
            longitude=-97.77,
            local_time="1949-05-06 21:00",
            timezone=zone,
            margin_minutes=10,
        ),
        gives_verdict(object="Saturn"),
    )
    detective(claude).solve("Bright light at 9 PM Central Standard Time, Camp Hood, Texas")
    found = json.loads(claude.tool_result()["content"])
    assert found["clock_used"] == clock
    assert ("Mercury" in [s["name"] for s in found["moon_and_planets"]]) is mercury
    assert found["moon_and_planets"][0]["visible_from"].startswith("1949-05-06 20:5")
