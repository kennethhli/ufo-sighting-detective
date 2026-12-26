import json
from collections import Counter
from pathlib import Path

CASES = json.loads((Path(__file__).parents[1] / "evals" / "blue_book.json").read_text())


def test_has_the_planned_mix_of_cases():
    assert Counter(case["group"] for case in CASES) == {
        "star or planet": 7,
        "meteor": 4,
        "balloon": 3,
        "aircraft": 3,
        "unidentified": 3,
    }


def test_no_case_is_used_twice():
    for key in ("id", "order", "source", "report"):
        assert len({case[key] for case in CASES}) == 20


def test_reports_do_not_give_away_the_answer():
    giveaways = ("Air Force concluded", "Blue Book", "official", "turned out to be", "meteor")
    for case in CASES:
        assert not [word for word in giveaways if word in case["report"]], case["id"]
        if case["expected"] not in ("Moon", "balloon"):
            # "Moon" and "balloon" do appear, but only as things the witness compared it to
            assert case["expected"] not in case["report"], case["id"]
