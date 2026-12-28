"""The website, which lets anyone hand a sighting to the detective"""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

import anthropic
import uvicorn
from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .detective import Case, Detective, DetectiveError
from .observer import Observer, TimeWindow, find_zone, timescale
from .planets import check_planets
from .stars import check_stars

EXAMPLES = Path(__file__).parent / "examples.json"
PAGE = Path("web/dist")
USAGE = Path("data/usage.db")

# Shorter than the command allows, since strangers are spending our money here
MAX_REPORT_LENGTH = 2_000
DAILY_LIMIT = 50


class Report(BaseModel):
    report: str = Field(max_length=MAX_REPORT_LENGTH)


class DailyLimit:
    """Counts investigations in a small database, so a restart doesn't reset the day"""

    def __init__(self, path: Path, limit: int):
        self.path = path
        self.limit = limit
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, cases INTEGER)")

    def take(self) -> bool:
        """Use up one investigation, or return False if today's are gone"""
        if self.limit < 1:
            return False
        today = datetime.now(UTC).date().isoformat()
        # One statement, so two people can't both grab the last one
        with closing(sqlite3.connect(self.path)) as db, db:
            changed = db.execute(
                "INSERT INTO usage VALUES (?, 1) "
                "ON CONFLICT (day) DO UPDATE SET cases = cases + 1 WHERE cases < ?",
                (today, self.limit),
            )
            return changed.rowcount == 1


def sky_map(asked: dict) -> dict:
    """Where everything was at the reported time, for drawing"""
    observer = Observer(asked["latitude"], asked["longitude"])
    window = TimeWindow.around_local(
        asked["local_time"], asked["timezone"], asked["margin_minutes"]
    )
    middle = window.start + (window.end - window.start) / 2
    moment = TimeWindow(middle, middle + timedelta(minutes=1))

    zone = find_zone(asked["timezone"])
    objects = []
    for kind, check in (("planet", check_planets), ("star", check_stars)):
        now = {s.name: s for s in check(observer, moment)}
        for s in check(observer, window):
            if any(o["name"] == s.name for o in objects):
                continue
            # Some things only showed up before or after, so use the closest they got
            seen = None
            if s.name in now:
                altitude, azimuth = now[s.name].start_altitude, now[s.name].start_azimuth
            elif s.start > middle:
                altitude, azimuth, seen = s.start_altitude, s.start_azimuth, s.start
            else:
                altitude, azimuth, seen = s.end_altitude, s.end_azimuth, s.end
            objects.append(
                {
                    "name": s.name,
                    "kind": "moon" if s.name == "Moon" else kind,
                    "altitude": round(altitude, 1),
                    "azimuth": round(azimuth, 1),
                    "magnitude": None if s.magnitude is None else round(s.magnitude, 1),
                    "shown_at": seen and seen.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                }
            )
    return {
        "local_time": asked["local_time"],
        "timezone": asked["timezone"],
        "latitude": asked["latitude"],
        "longitude": asked["longitude"],
        "margin_minutes": asked["margin_minutes"],
        "sun_altitude": round(float(observer.sun_altitude(timescale().from_datetime(middle))), 1),
        "objects": objects,
    }


@cache
def examples() -> list[dict]:
    """Real cases with the answers saved from the fair test, so they cost nothing to show"""
    cases = json.loads(EXAMPLES.read_text())
    return [{**case, "skies": [sky_map(asked) for asked in case.pop("asked")]} for case in cases]


def explain(error: Exception) -> str:
    """Turn a problem into something a visitor can use, without leaking the details"""
    if isinstance(error, anthropic.RateLimitError):
        return "Too many requests right now. Wait a minute and try again."
    if isinstance(error, anthropic.APIConnectionError):
        return "Couldn't reach Claude. Try again in a minute."
    if isinstance(error, anthropic.AuthenticationError):
        return "The site's API key isn't working, so only the example cases are available."
    if isinstance(error, DetectiveError):
        return "The detective couldn't finish this case. Try adding more detail."
    return "Something went wrong with this case. Try again in a minute."


def progress(detective: Detective, report: str) -> Iterator[str]:
    """One line of JSON for each thing that happens"""
    try:
        for step in detective.investigate(report):
            if isinstance(step, Case):
                event = {"type": "verdict", "verdict": step.verdict.model_dump()}
            else:
                event = {"type": "sky", "sky": sky_map(step["asked"])}
            yield json.dumps(event) + "\n"
    except (anthropic.APIError, DetectiveError, ValueError) as error:
        print(f"Case failed: {type(error).__name__}: {error}")
        yield json.dumps({"type": "error", "message": explain(error)}) + "\n"


def create_app(
    client: anthropic.Anthropic | None, usage: Path = USAGE, limit: int = DAILY_LIMIT
) -> FastAPI:
    """Build the site, and without a client only the examples work"""
    app = FastAPI(title="UFO Sighting Detective")
    daily = DailyLimit(usage, limit)
    detective = Detective(client) if client else None

    @app.get("/api/examples")
    def list_examples() -> list[dict]:
        return examples()

    @app.post("/api/investigate")
    def investigate(body: Report) -> StreamingResponse:
        if not body.report.strip():
            raise HTTPException(422, "Describe what you saw first.")
        if detective is None:
            raise HTTPException(
                503, "This site has no API key, so only the example cases are available."
            )
        if not daily.take():
            raise HTTPException(
                429, "Today's free investigations are used up. The example cases still work."
            )
        return StreamingResponse(
            progress(detective, body.report), media_type="application/x-ndjson"
        )

    if PAGE.is_dir():
        app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app


def main() -> None:
    load_dotenv(find_dotenv(usecwd=True))
    client = anthropic.Anthropic() if os.environ.get("ANTHROPIC_API_KEY") else None
    if client is None:
        print("No ANTHROPIC_API_KEY in .env, so only the example cases will work")
    if not PAGE.is_dir():
        print(
            "The page isn't built yet. Run: npm --prefix web install && npm --prefix web run build"
        )
    limit = int(os.environ.get("DAILY_LIMIT", DAILY_LIMIT))
    uvicorn.run(create_app(client, limit=limit), host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
