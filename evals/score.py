"""Runs the detective on the Blue Book cases and counts how often it agrees with the Air Force

This calls the real Claude, so it costs a little money
"""

import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
from dotenv import find_dotenv, load_dotenv

from ufo_sighting_detective.detective import DEFAULT_MODEL, PRICES, Case, Detective, DetectiveError

HERE = Path(__file__).parent
GROUPS = ["star or planet", "meteor", "balloon", "aircraft", "unidentified"]


def agrees(expected: str, case: Case) -> bool:
    """Whether the detective reached the same answer as the Air Force"""
    verdict = case.verdict
    if expected == "unidentified":
        return verdict.verdict == "unexplained"
    if expected in ("meteor", "balloon", "aircraft"):
        return verdict.verdict == "unchecked" and verdict.object == expected
    if verdict.verdict != "identified":
        return False
    if expected == "any star or planet":
        # The Moon has its own label in the Air Force files, so it doesn't count here
        found = [check["found"] for check in case.checks]
        names = {s["name"] for f in found for s in f["moon_and_planets"] + f["bright_stars"]}
        return verdict.object in names - {"Moon"}
    return verdict.object == expected


def run_case(detective: Detective, entry: dict) -> dict:
    # Only the report goes to Claude, never the official answer
    result = {"id": entry["id"], "group": entry["group"], "expected": entry["expected"]}
    try:
        case = detective.solve(entry["report"])
    except DetectiveError as error:
        # No answer counts as a wrong answer
        return {**result, "correct": False, "error": str(error), "cost": None}
    return {
        **result,
        "correct": agrees(entry["expected"], case),
        **case.verdict.model_dump(),
        "checks": case.checks,
        "cost": round(case.cost, 6),
    }


def show(results: list[dict]) -> None:
    for r in results:
        answer = r.get("error") or r["object"] or r["verdict"].replace("_", " ")
        mark = "yes" if r["correct"] else "no"
        print(f"{mark:4} {r['id']:16} {r['expected']:19} {answer}")
    right = Counter(r["group"] for r in results if r["correct"])
    total = Counter(r["group"] for r in results)
    print()
    for group in GROUPS:
        if total[group]:
            print(f"{group:16} {right[group]} of {total[group]}")
    print(f"{'total':16} {right.total()} of {total.total()}")
    print(f"\nCost ${sum(r['cost'] or 0 for r in results):.4f}")


def main(argv=None, client: anthropic.Anthropic | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score the detective on the Blue Book cases.")
    parser.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL)
    parser.add_argument(
        "--cases", type=Path, default=HERE / "blue_book.json", help="which set of cases to use"
    )
    parser.add_argument("--out", type=Path, help="where to save the full answers")
    args = parser.parse_args(argv)

    name = args.model if args.cases.stem == "blue_book" else f"{args.model}-{args.cases.stem}"
    out = args.out or HERE / "results" / f"{name}.json"
    if out.exists():
        # Rerunning until the score looks good would be cheating
        sys.exit(f"{out} already exists. Use --out to save this run somewhere else")
    if client is None:
        load_dotenv(find_dotenv(usecwd=True))
        client = anthropic.Anthropic(max_retries=5)

    entries = json.loads(args.cases.read_text())
    detective = Detective(client, args.model)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda entry: run_case(detective, entry), entries))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    show(results)


if __name__ == "__main__":
    main()
