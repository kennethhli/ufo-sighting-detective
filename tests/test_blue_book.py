import json
from collections import Counter
from pathlib import Path

import pytest

EVALS = Path(__file__).parents[1] / "evals"
FIRST = json.loads((EVALS / "blue_book.json").read_text())
SECOND = json.loads((EVALS / "blue_book_2.json").read_text())


# The second set has 6 stars and planets because the unread files ran out
@pytest.mark.parametrize(("cases", "stars"), [(FIRST, 7), (SECOND, 6)])
def test_has_the_planned_mix_of_cases(cases, stars):
    assert Counter(case["group"] for case in cases) == {
        "star or planet": stars,
        "meteor": 4,
        "balloon": 3,
        "aircraft": 3,
        "unidentified": 3,
    }


def test_no_case_is_used_twice():
    # This covers both sets together, so the second one really is new
    for key in ("id", "order", "source", "report"):
        assert len({case[key] for case in FIRST + SECOND}) == 39


def test_second_set_starts_after_the_first_pick_ended():
    assert min(case["order"] for case in SECOND) >= 129


def test_reports_do_not_give_away_the_answer():
    giveaways = ("Air Force concluded", "Blue Book", "official", "turned out to be", "meteor")
    for case in FIRST + SECOND:
        assert not [word for word in giveaways if word in case["report"]], case["id"]
        if case["expected"] not in ("Moon", "balloon"):
            # "Moon" and "balloon" do appear, but only as things the witness compared it to
            assert case["expected"] not in case["report"], case["id"]
