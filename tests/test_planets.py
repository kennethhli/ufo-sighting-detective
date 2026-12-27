from datetime import UTC, datetime, timedelta

import pytest

from ufo_sighting_detective import Observer, TimeWindow, check_planets
from ufo_sighting_detective.observer import ephemeris, timescale
from ufo_sighting_detective.planets import PLANETS, planetary_magnitude

PARIS = Observer(48.8566, 2.3522)
FRESNO = Observer(36.7378, -119.7871)
PARIS_TIME = datetime(2020, 12, 21, 16, 45, tzinfo=UTC)
FRESNO_TIME = datetime(2023, 3, 2, 2, 30, tzinfo=UTC)

# Azimuth, altitude and magnitude from NASA's JPL Horizons, grabbed on 2026-12-26
# Airless, meaning they ignore how the atmosphere bends light
HORIZONS = [
    (PARIS, PARIS_TIME, "Mercury", 241.158796, -8.295944, -1.269),
    (PARIS, PARIS_TIME, "Venus", 262.164376, -20.731472, -3.920),
    (PARIS, PARIS_TIME, "Mars", 129.265200, 40.117948, -0.580),
    (PARIS, PARIS_TIME, "Jupiter", 219.302938, 11.382388, -1.977),
    (PARIS, PARIS_TIME, "Saturn", 219.362176, 11.466482, 0.682),
    (PARIS, PARIS_TIME, "Moon", 161.881184, 32.835825, None),
    (FRESNO, FRESNO_TIME, "Mercury", 267.852766, -20.924538, -0.655),
    (FRESNO, FRESNO_TIME, "Venus", 258.605339, 21.564592, -3.942),
    (FRESNO, FRESNO_TIME, "Mars", 175.018781, 78.640314, 0.378),
    (FRESNO, FRESNO_TIME, "Jupiter", 258.066759, 21.563404, -2.094),
    (FRESNO, FRESNO_TIME, "Saturn", 268.547654, -19.945357, 0.892),
    (FRESNO, FRESNO_TIME, "Moon", 105.255660, 65.880362, None),
]


@pytest.mark.parametrize(("place", "when", "name", "azimuth", "altitude", "magnitude"), HORIZONS)
def test_positions_match_nasa(place, when, name, azimuth, altitude, magnitude):
    time = timescale().from_datetime(when)
    seen = place.in_solar_system.at(time).observe(ephemeris()[PLANETS.get(name, "moon")])
    alt, az, _ = seen.apparent().altaz()
    assert alt.degrees == pytest.approx(altitude, abs=0.02)
    assert az.degrees == pytest.approx(azimuth, abs=0.02)
    if magnitude is not None:
        assert float(planetary_magnitude(seen)) == pytest.approx(magnitude, abs=0.15)


@pytest.mark.parametrize(
    ("place", "when", "altitude"),
    [(PARIS, PARIS_TIME, -7.653784), (FRESNO, FRESNO_TIME, -8.110129)],
)
def test_sun_altitude_matches_nasa(place, when, altitude):
    assert place.sun_altitude(timescale().from_datetime(when)) == pytest.approx(altitude, abs=0.02)


def around(when, minutes=10):
    return TimeWindow.around(when, timedelta(minutes=minutes))


def test_reports_only_what_was_visible():
    # Mercury and Venus had already set in Paris by then
    names = [s.name for s in check_planets(PARIS, around(PARIS_TIME))]
    assert names == ["Moon", "Jupiter", "Mars", "Saturn"]


def names(place, when):
    return [s.name for s in check_planets(place, around(when))]


def test_only_the_moon_and_venus_show_in_daylight():
    # Jupiter was up right beside Venus, but it's too faint
    afternoon = datetime(2023, 3, 1, 22, 0, tzinfo=UTC)
    assert names(FRESNO, afternoon) == ["Moon", "Venus"]


def test_venus_is_lost_in_the_glare_near_the_sun():
    # It was only about a degree from the Sun that week
    assert "Venus" not in names(FRESNO, datetime(2024, 6, 4, 20, 0, tzinfo=UTC))


def test_a_new_moon_is_not_listed():
    # Hours before the eclipse, so the Moon was up but right by the Sun
    assert "Moon" not in names(FRESNO, datetime(2024, 4, 8, 16, 0, tzinfo=UTC))


def test_a_thin_moon_shows_after_sunset_but_not_before():
    # Two days after new, about 20 degrees from the Sun
    window = TimeWindow.around(datetime(2024, 4, 10, 2, 30, tzinfo=UTC), timedelta(hours=1))
    moon = next(s for s in check_planets(FRESNO, window) if s.name == "Moon")
    assert moon.start > window.start
    assert FRESNO.sun_altitude(timescale().from_datetime(moon.start)) == pytest.approx(-1, abs=0.4)


def test_sighting_ends_when_planet_sets():
    window = TimeWindow(FRESNO_TIME, FRESNO_TIME + timedelta(hours=4))
    venus = next(s for s in check_planets(FRESNO, window) if s.name == "Venus")
    assert venus.start == FRESNO_TIME
    assert venus.end < window.end
    assert venus.end_altitude == pytest.approx(5, abs=0.3)
    assert venus.direction == "W"
