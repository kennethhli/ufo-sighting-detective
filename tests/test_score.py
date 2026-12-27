import json

import pytest
import score
from fake_claude import FakeClaude, asks_for_sky, gives_verdict, message

from ufo_sighting_detective.detective import Case, Detective, Verdict

SKY = {
    "asked": {},
    "found": {
        "moon_and_planets": [{"name": "Moon"}, {"name": "Venus"}],
        "bright_stars": [{"name": "Sirius"}],
        "satellites": {"checked": False},
    },
}


@pytest.mark.parametrize(
    ("expected", "verdict", "answer", "correct"),
    [
        ("Venus", "identified", "Venus", True),
        ("Venus", "identified", "Sirius", False),
        ("Moon", "identified", "Moon", True),
        ("any star or planet", "identified", "Sirius", True),
        ("any star or planet", "identified", "Venus", True),
        ("any star or planet", "identified", "Moon", False),
        ("any star or planet", "unexplained", None, False),
        ("meteor", "unchecked", "meteor", True),
        ("meteor", "unchecked", "aircraft", False),
        ("balloon", "unexplained", None, False),
        ("unidentified", "unexplained", None, True),
        ("unidentified", "not_enough_information", None, False),
        ("unidentified", "unchecked", "something else", False),
    ],
)
def test_scoring_rules(expected, verdict, answer, correct):
    verdict = Verdict(
        verdict=verdict, object=answer, confidence=50, summary="", evidence=[], ruled_out=[]
    )
    assert score.agrees(expected, Case(verdict, "claude-haiku-5-5", [SKY])) is correct


ENTRY = {"id": "x", "group": "meteor", "expected": "meteor", "report": "A quick flash"}


def test_claude_never_sees_the_answer():
    claude = FakeClaude(asks_for_sky(), gives_verdict(verdict="unchecked", object="meteor"))
    result = score.run_case(Detective(claude.client), {**ENTRY, "official_conclusion": "SECRET"})
    assert result["correct"]
    assert claude.requests[0]["messages"][0]["content"] == "<report>\nA quick flash\n</report>"
    assert "SECRET" not in str(claude.requests)


def test_no_answer_counts_as_wrong():
    claude = FakeClaude(message([], "refusal"))
    result = score.run_case(Detective(claude.client), ENTRY)
    assert not result["correct"]
    assert "refusal" in result["error"]


def test_will_not_replace_an_earlier_result(tmp_path):
    old = tmp_path / "old.json"
    old.write_text("first run")
    with pytest.raises(SystemExit, match="already exists"):
        score.main(["--out", str(old)], client=FakeClaude().client)
    assert old.read_text() == "first run"


def test_can_score_another_set_of_cases(tmp_path):
    cases = tmp_path / "other.json"
    cases.write_text(json.dumps([ENTRY]))
    out = tmp_path / "out.json"
    claude = FakeClaude(asks_for_sky(), gives_verdict(verdict="unchecked", object="meteor"))
    score.main(["--cases", str(cases), "--out", str(out)], client=claude.client)
    assert [result["id"] for result in json.loads(out.read_text())] == ["x"]
