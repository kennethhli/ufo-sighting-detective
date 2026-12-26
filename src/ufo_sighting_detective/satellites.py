"""Which satellites could be seen passing over?"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from skyfield.api import EarthSatellite

from .observer import Observer, TimeWindow, compass, ephemeris, runs, timescale

STEP = timedelta(seconds=10)
MIN_ALTITUDE = 10.0

# Satellites only stand out once the Sun is at least this far below the horizon
MAX_SUN_ALTITUDE = -6.0

# Orbit data goes stale fast, and after a week or two a satellite can be minutes off
MAX_ORBIT_AGE = timedelta(days=7)


@dataclass(frozen=True)
class SatellitePass:
    """A stretch of time when a satellite was in sunlight and the sky was dark

    It still might have been too faint to see
    Orbit data doesn't say how bright a satellite is, and plenty of them need binoculars
    """

    name: str
    catalog_number: int
    start: datetime
    peak: datetime
    end: datetime
    start_altitude: float
    peak_altitude: float
    end_altitude: float
    start_azimuth: float
    end_azimuth: float
    beginning: str
    ending: str

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    @property
    def path(self) -> str:
        return f"{compass(self.start_azimuth)} to {compass(self.end_azimuth)}"


@dataclass(frozen=True)
class SatelliteCheck:
    """The passes found, plus what couldn't be checked"""

    passes: list[SatellitePass] = field(default_factory=list)
    checked: int = 0
    stale: list[str] = field(default_factory=list)  # Orbit data is from too long before or after
    failed: list[str] = field(default_factory=list)  # The orbit math didn't work out


def load_tles(path: str | Path) -> list[EarthSatellite]:
    """Read satellite orbits from a TLE file, with or without names"""
    lines = [line.rstrip() for line in Path(path).read_text().splitlines() if line.strip()]
    satellites = []
    name = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.startswith("1 "):
            if name is not None or line.startswith("2 "):
                raise ValueError(f"{path}: expected orbit line 1 but found {line!r}")
            name = line.removeprefix("0 ").strip()
            i += 1
            continue
        if i + 1 >= len(lines) or not lines[i + 1].startswith("2 "):
            raise ValueError(f"{path}: orbit line 1 has no matching line 2: {line!r}")
        second = lines[i + 1]
        for text in (line, second):
            _verify_checksum(path, text)
        if line[2:7] != second[2:7]:
            raise ValueError(f"{path}: lines 1 and 2 are for different satellites: {line!r}")
        satellites.append(
            EarthSatellite(line, second, name or f"Satellite {line[2:7].strip()}", timescale())
        )
        name = None
        i += 2
    if name is not None:
        raise ValueError(f"{path}: {name!r} has no orbit lines after it")
    if not satellites:
        raise ValueError(f"{path}: no satellites found")
    return satellites


def _verify_checksum(path, line: str) -> None:
    # The last digit should match the sum of the rest, where a minus sign counts as 1
    total = sum(int(c) if c.isdecimal() else c == "-" for c in line[:68])
    if len(line) != 69 or line[68] != str(total % 10):
        raise ValueError(f"{path}: damaged orbit line: {line!r}")


def _beginning(first: int, up: np.ndarray, dark: np.ndarray) -> str:
    """Why a satellite wasn't visible a moment earlier"""
    if first == 0:
        return "already visible when the time window started"
    if not up[first - 1]:
        return f"climbed above {MIN_ALTITUDE:.0f} degrees"
    if not dark[first - 1]:
        return "the sky got dark enough to see it"
    return "came out of Earth's shadow, so it seemed to appear out of nowhere"


def _ending(last: int, up: np.ndarray, dark: np.ndarray) -> str:
    """Why a satellite stopped being visible"""
    if last == len(up) - 1:
        return "still visible when the time window ended"
    if not up[last + 1]:
        return f"sank below {MIN_ALTITUDE:.0f} degrees"
    if not dark[last + 1]:
        return "the sky got too bright to see it"
    return "went into Earth's shadow, so it seemed to fade out"


def check_satellites(
    observer: Observer, window: TimeWindow, satellites: list[EarthSatellite]
) -> SatelliteCheck:
    """Find satellites that were overhead and in sunlight while the sky was dark"""
    fresh, stale, failed = [], [], []
    for satellite in satellites:
        epoch = satellite.epoch.utc_datetime()
        too_old = window.end - epoch > MAX_ORBIT_AGE
        too_new = epoch - window.start > MAX_ORBIT_AGE
        if too_old or too_new:
            stale.append(satellite.name)
        else:
            fresh.append(satellite)

    moments = window.samples(STEP)
    times = timescale().from_datetimes(moments)
    dark = observer.sun_altitude(times) <= MAX_SUN_ALTITUDE

    passes = []
    if dark.any():
        for satellite in fresh:
            altitude, azimuth, _ = (satellite - observer.topos).at(times).altaz()
            altitude, azimuth = altitude.degrees, azimuth.degrees
            if np.isnan(altitude).any():
                failed.append(satellite.name)
                continue
            candidate = dark & (altitude >= MIN_ALTITUDE)
            if not candidate.any():
                continue
            # Checking for sunlight is slow, so skip the times when we couldn't see it anyway
            up = altitude >= MIN_ALTITUDE
            where = np.flatnonzero(candidate)
            candidate[where] = satellite.at(times[where]).is_sunlit(ephemeris())
            for first, last in runs(candidate):
                peak = first + int(np.argmax(altitude[first : last + 1]))
                passes.append(
                    SatellitePass(
                        name=satellite.name,
                        catalog_number=satellite.model.satnum,
                        start=moments[first],
                        peak=moments[peak],
                        end=moments[last],
                        start_altitude=float(altitude[first]),
                        peak_altitude=float(altitude[peak]),
                        end_altitude=float(altitude[last]),
                        start_azimuth=float(azimuth[first]),
                        end_azimuth=float(azimuth[last]),
                        beginning=_beginning(first, up, dark),
                        ending=_ending(last, up, dark),
                    )
                )
    passes.sort(key=lambda p: p.start)
    return SatelliteCheck(passes, len(fresh) - len(failed), stale, failed)
