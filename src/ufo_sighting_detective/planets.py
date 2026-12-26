"""Which planets were visible, and was the Moon up?"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from skyfield.magnitudelib import planetary_magnitude

from .observer import Observer, TimeWindow, compass, ephemeris, runs, timescale

STEP = timedelta(minutes=1)

# Any lower and trees, buildings or haze usually get in the way
MIN_ALTITUDE = 5.0

# No Uranus or Neptune, nobody is spotting those by accident
PLANETS = {
    "Mercury": "mercury",
    "Venus": "venus",
    "Mars": "mars",
    "Jupiter": "jupiter barycenter",
    "Saturn": "saturn barycenter",
}


@dataclass(frozen=True)
class PlanetSighting:
    """A stretch of time when you could see something without it dropping out of view"""

    name: str
    start: datetime
    end: datetime
    start_altitude: float
    start_azimuth: float
    end_altitude: float
    end_azimuth: float
    magnitude: float | None  # Lower means brighter, and the Moon has none

    @property
    def direction(self) -> str:
        return compass(self.start_azimuth)


def faintest_visible(sun_altitude: np.ndarray) -> np.ndarray:
    """How bright something has to be before a regular person would notice it

    These numbers are rules of thumb, not measurements
    Lower means brighter, so -inf means no planet stands a chance
    """
    return np.select(
        [sun_altitude > -0.833, sun_altitude > -6, sun_altitude > -12],
        [-np.inf, -2.0, 1.0],
        default=3.0,
    )


def check_planets(observer: Observer, window: TimeWindow) -> list[PlanetSighting]:
    """Find which planets you could see and whether the Moon was up, assuming no clouds"""
    moments = window.samples(STEP)
    times = timescale().from_datetimes(moments)
    here = observer.in_solar_system.at(times)
    limit = faintest_visible(observer.sun_altitude(times))

    sightings = []
    for name, key in {"Moon": "moon", **PLANETS}.items():
        astrometric = here.observe(ephemeris()[key])
        altitude, azimuth, _ = astrometric.apparent().altaz()
        altitude, azimuth = altitude.degrees, azimuth.degrees
        up = altitude >= MIN_ALTITUDE
        if name == "Moon":
            # You can often see the Moon in daylight, though a thin crescent is easy to miss
            magnitude = None
        else:
            magnitude = np.asarray(planetary_magnitude(astrometric))
            up &= magnitude <= limit
        for first, last in runs(up):
            sightings.append(
                PlanetSighting(
                    name=name,
                    start=moments[first],
                    end=moments[last],
                    start_altitude=float(altitude[first]),
                    start_azimuth=float(azimuth[first]),
                    end_altitude=float(altitude[last]),
                    end_azimuth=float(azimuth[last]),
                    magnitude=None if magnitude is None else float(magnitude[first]),
                )
            )
    # Brightest first, and the Moon beats everything
    return sorted(sightings, key=lambda s: -np.inf if s.magnitude is None else s.magnitude)
