"""Where and when a sighting happened, plus the astronomy data everything else uses"""

import re
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from functools import cache
from zoneinfo import ZoneInfo

import numpy as np
from skyfield.api import Loader, load, wgs84
from skyfield_data import get_skyfield_data_path

COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")

# The planet data (DE421) only covers about this range
EARLIEST = datetime(1900, 1, 1, tzinfo=UTC)
LATEST = datetime(2050, 1, 1, tzinfo=UTC)

# If you can't narrow it down to a day, the time isn't much use anyway
MAX_WINDOW = timedelta(hours=24)


@cache
def ephemeris():
    """Planet positions, which come with skyfield-data so there's nothing to download"""
    with warnings.catch_warnings():
        # It complains about an old Earth rotation file, but we don't use that one
        warnings.filterwarnings("ignore", message=".*finals2000A", category=RuntimeWarning)
        folder = get_skyfield_data_path()
    return Loader(folder, verbose=False)("de421.bsp")


@cache
def timescale():
    return load.timescale(builtin=True)


def compass(azimuth: float) -> str:
    """Turn degrees clockwise from north into a direction like 'SW'"""
    return COMPASS[round(azimuth / 45) % 8]


@dataclass(frozen=True)
class Observer:
    latitude: float
    longitude: float
    elevation_m: float = 0

    def __post_init__(self):
        if not -90 <= self.latitude <= 90:
            raise ValueError(f"Latitude must be between -90 and 90, got {self.latitude}")
        if not -180 <= self.longitude <= 180:
            raise ValueError(f"Longitude must be between -180 and 180, got {self.longitude}")

    @property
    def topos(self):
        """Where you are on Earth, used for satellites"""
        return wgs84.latlon(self.latitude, self.longitude, elevation_m=self.elevation_m)

    @property
    def in_solar_system(self):
        """Where you are in the solar system, used for planets"""
        return ephemeris()["earth"] + self.topos

    def sun_altitude(self, times) -> np.ndarray:
        """How many degrees up the Sun is, negative once it has set"""
        sun = self.in_solar_system.at(times).observe(ephemeris()["sun"]).apparent()
        return sun.altaz()[0].degrees


def find_zone(name: str) -> tzinfo:
    """Look up a place like 'America/Chicago', or a fixed offset like 'UTC-6'"""
    if offset := re.fullmatch(r"UTC([+-])(\d{1,2})(?::([0-5]\d))?", name):
        sign, hours, minutes = offset.groups()
        shift = timedelta(hours=int(hours), minutes=int(minutes or 0))
        # No place on Earth is further than this from UTC
        if shift <= timedelta(hours=14):
            return timezone(-shift if sign == "-" else shift)
        raise ValueError(f"Unknown time zone: {name}")
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        raise ValueError(f"Unknown time zone: {name}") from None


@dataclass(frozen=True)
class TimeWindow:
    """A range of times, since people rarely remember the exact minute"""

    start: datetime
    end: datetime

    def __post_init__(self):
        if self.start.utcoffset() is None or self.end.utcoffset() is None:
            raise ValueError("Times need a time zone")
        if self.end <= self.start:
            raise ValueError("The end time must be after the start time")
        if self.end - self.start > MAX_WINDOW:
            raise ValueError("The time window can't be longer than 24 hours")
        if self.start < EARLIEST or self.end > LATEST:
            raise ValueError("Only dates from 1900 through 2049 are supported")

    @classmethod
    def around(cls, moment: datetime, margin: timedelta) -> "TimeWindow":
        return cls(moment - margin, moment + margin)

    @classmethod
    def around_local(cls, time: str, timezone: str, margin_minutes: float) -> "TimeWindow":
        """Build a window from a local time like '2023-03-01 18:30'"""
        zone = find_zone(timezone)
        moment = datetime.fromisoformat(time)
        if moment.tzinfo is not None:
            raise ValueError("Use a local time with no offset, the time zone goes separately")
        try:
            margin = timedelta(minutes=margin_minutes)
            return cls.around(moment.replace(tzinfo=zone), margin)
        except OverflowError:
            raise ValueError("That time or margin is out of range") from None

    def samples(self, step: timedelta) -> list[datetime]:
        """Evenly spaced times in UTC, always including the start and end"""
        # Stick to UTC so daylight saving can't add or drop an hour
        start, end = self.start.astimezone(UTC), self.end.astimezone(UTC)
        moments = []
        while start < end:
            moments.append(start)
            start += step
        return [*moments, end]


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Find each streak of True values and return where it starts and ends"""
    padded = np.concatenate(([False], mask, [False])).astype(int)
    changes = np.diff(padded)
    starts = np.flatnonzero(changes == 1)
    ends = np.flatnonzero(changes == -1) - 1
    return list(zip(starts.tolist(), ends.tolist(), strict=True))
