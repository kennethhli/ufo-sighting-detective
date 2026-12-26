"""The ufo-detective command, which investigates a sighting report"""

import argparse
import sys

import anthropic
from dotenv import find_dotenv, load_dotenv

from .detective import DEFAULT_MODEL, PRICES, Case, Detective, DetectiveError
from .satellites import load_tles

HEADLINES = {
    "unexplained": "Unexplained",
    "not_enough_information": "Not enough information",
}


def show(case: Case) -> None:
    verdict = case.verdict
    if verdict.verdict == "unchecked":
        headline = f"Nothing we checked fits, best guess: {verdict.object}"
    else:
        headline = HEADLINES.get(verdict.verdict) or f"Probably {verdict.object}"
    # A confidence number doesn't mean much when there was nothing to check
    if verdict.verdict != "not_enough_information":
        headline += f" ({verdict.confidence}% confident)"
    print(f"{headline}\n")
    print(verdict.summary)
    if verdict.evidence:
        print("\nEvidence")
        for item in verdict.evidence:
            print(f"  - {item}")
    if verdict.ruled_out:
        print("\nRuled out")
        for item in verdict.ruled_out:
            print(f"  - {item.object}: {item.reason}")
    if case.checks and not any(c["found"]["satellites"]["checked"] for c in case.checks):
        print("\nSatellites were not checked. Use --tle to add orbit data from around that date.")
    count = len(case.checks)
    print(f"\n{count} sky check{'' if count == 1 else 's'}, {case.model}, ${case.cost:.4f}")


def main(argv=None, client: anthropic.Anthropic | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="ufo-detective", description="Work out what someone probably saw in the sky."
    )
    parser.add_argument("report", help="the sighting report, with the place, date, and time")
    parser.add_argument("--tle", help="file of satellite orbits from around that date")
    parser.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL)
    args = parser.parse_args(argv)

    if client is None:
        load_dotenv(find_dotenv(usecwd=True))
        client = anthropic.Anthropic()
        if not (client.api_key or client.auth_token or client.credentials):
            sys.exit("No API key found. Add ANTHROPIC_API_KEY=your-key to a file named .env")
    try:
        satellites = load_tles(args.tle) if args.tle else None
        detective = Detective(client, args.model, satellites)
        show(detective.solve(args.report))
    except (ValueError, OSError) as error:
        parser.error(str(error))
    except DetectiveError as error:
        sys.exit(f"Couldn't finish the case: {error}")
    except anthropic.AuthenticationError:
        sys.exit("Claude rejected the API key. Check ANTHROPIC_API_KEY in your .env file.")
    except anthropic.RateLimitError:
        sys.exit("Too many requests right now. Wait a minute and try again.")
    except anthropic.APIStatusError as error:
        sys.exit(f"Claude returned an error ({error.status_code}): {error.message}")
    except anthropic.APIConnectionError:
        sys.exit("Couldn't reach Claude. Check your internet connection.")


if __name__ == "__main__":
    main()
