from datetime import UTC, datetime, timedelta

import pytest

from ufo_sighting_detective import Observer, TimeWindow, check_stars
from ufo_sighting_detective.observer import timescale
from ufo_sighting_detective.stars import star

PARIS = Observer(48.8566, 2.3522)
FRESNO = Observer(36.7378, -119.7871)
SYDNEY = Observer(-33.8688, 151.2093)
PARIS_TIME = datetime(2020, 12, 21, 16, 45, tzinfo=UTC)
FRESNO_TIME = datetime(2023, 3, 2, 2, 30, tzinfo=UTC)
SYDNEY_TIME = datetime(2024, 6, 15, 10, 0, tzinfo=UTC)

# Azimuth and altitude from Astropy, which does the same math with completely different code
ASTROPY = [
    (PARIS, PARIS_TIME, "Vega", 283.0397, 43.5778),
    (PARIS, PARIS_TIME, "Capella", 52.9900, 30.0040),
    (PARIS, PARIS_TIME, "Arcturus", 313.0234, -8.9154),
    (FRESNO, FRESNO_TIME, "Sirius", 152.4802, 31.8400),
    (FRESNO, FRESNO_TIME, "Betelgeuse", 157.0473, 58.7756),
    (FRESNO, FRESNO_TIME, "Capella", 9.5942, 80.5628),
    (SYDNEY, SYDNEY_TIME, "Alpha Centauri", 164.9078, 61.2610),
    (SYDNEY, SYDNEY_TIME, "Arcturus", 10.3619, 36.4129),
    (SYDNEY, SYDNEY_TIME, "Canopus", 216.5307, 16.0991),
]


def around(when):
    return TimeWindow.around(when, timedelta(minutes=10))


@pytest.mark.parametrize(("place", "when", "name", "azimuth", "altitude"), ASTROPY)
def test_positions_match_astropy(place, when, name, azimuth, altitude):
    time = timescale().from_datetime(when)
    alt, az, _ = place.in_solar_system.at(time).observe(star(name)).apparent().altaz()
    assert alt.degrees == pytest.approx(altitude, abs=0.02)
    assert az.degrees == pytest.approx(azimuth, abs=0.02)


def test_lists_the_brightest_star_first():
    # Sirius outshines every other star, and it was up in Fresno that evening
    later = FRESNO_TIME + timedelta(hours=1)
    stars = check_stars(FRESNO, around(later))
    assert stars[0].name == "Sirius"
    assert [s.magnitude for s in stars] == sorted(s.magnitude for s in stars)


def test_southern_stars_never_show_up_in_paris():
    nights = [PARIS_TIME + timedelta(days=d, hours=5) for d in range(0, 365, 30)]
    seen = {s.name for night in nights for s in check_stars(PARIS, around(night))}
    assert "Vega" in seen
    assert not seen & {"Canopus", "Alpha Centauri", "Hadar", "Acrux", "Achernar"}


def test_no_stars_in_daylight():
    assert check_stars(FRESNO, around(datetime(2023, 3, 1, 20, 0, tzinfo=UTC))) == []
