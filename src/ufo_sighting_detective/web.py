"""The website, which lets anyone hand a sighting to the detective"""

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from functools import cache
from ipaddress import ip_address, ip_network
from pathlib import Path

import anthropic
import psycopg
import uvicorn
from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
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
VISITOR_LIMIT = 5

# Any number works, as long as nothing else in the database locks the same one
POSTGRES_LOCK = 1947


class Report(BaseModel):
    report: str = Field(max_length=MAX_REPORT_LENGTH)


class SiteLimitReached(Exception):
    """Everyone together has used up today's investigations"""


class VisitorLimitReached(Exception):
    """This visitor has used up their share for today"""


class DailyLimit:
    """Counts investigations in a database, so a restart doesn't reset the day

    That's a local file by default, or Postgres when the site is online
    """

    def __init__(self, database: str | Path, limit: int, visitor_limit: int):
        self.database = database
        self.limit = limit
        self.visitor_limit = visitor_limit

    @contextmanager
    def locked(self) -> Iterator[Callable]:
        """Hand over a way to run SQL, with everyone else waiting their turn until it's done"""
        if isinstance(self.database, Path):
            self.database.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.database)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                yield db.execute
        else:
            # Neon shares connections between visitors, which prepared statements don't survive
            with psycopg.connect(self.database, connect_timeout=10, prepare_threshold=None) as db:
                db.execute("SELECT pg_advisory_xact_lock(%s)", (POSTGRES_LOCK,))
                yield lambda sql, values=(): db.execute(sql.replace("?", "%s"), values)

    def take(self, visitor: str) -> None:
        """Use up one investigation, or raise if there are none left"""
        today = datetime.now(UTC).date().isoformat()
        with self.locked() as run:
            run("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, cases INTEGER)")
            run(
                "CREATE TABLE IF NOT EXISTS visitors "
                "(day TEXT, visitor TEXT, cases INTEGER, PRIMARY KEY (day, visitor))"
            )
            # No reason to hang on to anyone's address after the day is over
            run("DELETE FROM visitors WHERE day <> ?", (today,))
            total = run("SELECT cases FROM usage WHERE day = ?", (today,)).fetchone()
            if (total[0] if total else 0) >= self.limit:
                raise SiteLimitReached
            theirs = run(
                "SELECT cases FROM visitors WHERE day = ? AND visitor = ?", (today, visitor)
            ).fetchone()
            if (theirs[0] if theirs else 0) >= self.visitor_limit:
                raise VisitorLimitReached
            run(
                "INSERT INTO usage VALUES (?, 1) "
                "ON CONFLICT (day) DO UPDATE SET cases = usage.cases + 1",
                (today,),
            )
            run(
                "INSERT INTO visitors VALUES (?, ?, 1) "
                "ON CONFLICT (day, visitor) DO UPDATE SET cases = visitors.cases + 1",
                (today, visitor),
            )


def visitor_id(host: str) -> str:
    """Who to count a report against, based on their internet address"""
    try:
        address = ip_address(host)
    except ValueError:
        return host
    if address.version == 4:
        return str(address)
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    # One home gets a huge block of IPv6 addresses, so count the whole block as one visitor
    return str(ip_network((int(address), 64), strict=False))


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
    client: anthropic.Anthropic | None,
    usage: str | Path = USAGE,
    limit: int = DAILY_LIMIT,
    visitor_limit: int = VISITOR_LIMIT,
    behind_proxy: bool = False,
) -> FastAPI:
    """Build the site, and without a client only the examples work"""
    app = FastAPI(title="UFO Sighting Detective")
    daily = DailyLimit(usage, limit, visitor_limit)
    detective = Detective(client) if client else None

    @app.get("/api/examples")
    def list_examples() -> list[dict]:
        return examples()

    @app.post("/api/investigate")
    def investigate(body: Report, request: Request) -> StreamingResponse:
        if not body.report.strip():
            raise HTTPException(422, "Describe what you saw first.")
        if detective is None:
            raise HTTPException(
                503, "New reports aren't set up yet, so only the example cases are available."
            )
        host = request.client.host if request.client else "unknown"
        if behind_proxy:
            # Vercel fills this in itself, but anywhere else a visitor could make it up
            host = request.headers.get("x-forwarded-for", host)
        try:
            daily.take(visitor_id(host))
        except SiteLimitReached:
            raise HTTPException(
                429, "Today's free investigations are used up. The example cases still work."
            ) from None
        except VisitorLimitReached:
            raise HTTPException(
                429,
                "You've used all your investigations for today. The example cases still work.",
            ) from None
        except (psycopg.Error, sqlite3.Error) as error:
            # If we can't count it, don't spend money on it
            print(f"Couldn't count a report: {type(error).__name__}: {error}")
            raise HTTPException(
                503, "Can't take new reports right now. The example cases still work."
            ) from None
        return StreamingResponse(
            progress(detective, body.report), media_type="application/x-ndjson"
        )

    app.frontend("/", directory=PAGE, check_dir=False)
    return app


def app_from_settings() -> FastAPI:
    """Build the site from .env, or from Vercel's settings when it's online"""
    load_dotenv(find_dotenv(usecwd=True))
    online = bool(os.environ.get("VERCEL"))
    client = anthropic.Anthropic() if os.environ.get("ANTHROPIC_API_KEY") else None
    if client is None:
        print("No ANTHROPIC_API_KEY, so only the example cases will work")
    database = os.environ.get("DATABASE_URL")
    if online and not database:
        # Files don't last on Vercel, so without a database nothing would stop the spending
        print("No DATABASE_URL, so only the example cases will work")
        client = None
    return create_app(
        client,
        usage=database or USAGE,
        limit=int(os.environ.get("DAILY_LIMIT", DAILY_LIMIT)),
        visitor_limit=int(os.environ.get("VISITOR_LIMIT", VISITOR_LIMIT)),
        behind_proxy=online,
    )


def main() -> None:
    if not PAGE.is_dir():
        print(
            "The page isn't built yet. Run: npm --prefix web install && npm --prefix web run build"
        )
    uvicorn.run(app_from_settings(), host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
