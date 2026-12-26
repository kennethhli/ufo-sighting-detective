"""Which of the brightest stars were visible?"""

import numpy as np
from skyfield.api import Star

from .observer import Observer, TimeWindow, timescale
from .planets import MIN_ALTITUDE, STEP, Sighting, brightest_first, faintest_visible, find_sightings

# The Hipparcos satellite measured where everything was in early 1991
CATALOG_EPOCH = 2448349.0625

# Right ascension and declination in degrees, yearly drift in milliarcseconds, then magnitude
# From NASA's copy of the Hipparcos catalog, https://heasarc.gsfc.nasa.gov/W3Browse/all/hipparcos.html
# Alpha Centauri is two stars that look like one, so it gets their combined brightness
STARS = {
    "Sirius": (101.28854105, -16.71314306, -546.01, -1223.08, -1.44),
    "Canopus": (95.98787763, -52.69571799, 19.99, 23.67, -0.62),
    "Alpha Centauri": (219.92041034, -60.83514707, -3678.19, 481.84, -0.27),
    "Arcturus": (213.91811403, 19.18726997, -1093.45, -1999.4, -0.05),
    "Vega": (279.23410832, 38.78299311, 201.02, 287.46, 0.03),
    "Capella": (79.17206517, 45.99902927, 75.52, -427.13, 0.08),
    "Rigel": (78.63446353, -8.20163919, 1.87, -0.56, 0.18),
    "Procyon": (114.82724194, 5.22750767, -716.57, -1034.58, 0.4),
    "Achernar": (24.42813204, -57.23666007, 88.02, -40.08, 0.45),
    "Betelgeuse": (88.79287161, 7.40703634, 27.33, 10.86, 0.45),
    "Hadar": (210.95601898, -60.3729784, -33.96, -25.06, 0.61),
    "Altair": (297.6945086, 8.86738491, 536.82, 385.54, 0.76),
    "Acrux": (186.64975585, -63.09905586, -35.37, -14.73, 0.77),
    "Aldebaran": (68.98000195, 16.50976164, 62.78, -189.36, 0.87),
    "Spica": (201.2983523, -11.16124491, -42.5, -31.73, 0.98),
    "Antares": (247.35194804, -26.43194608, -10.16, -23.21, 1.06),
    "Pollux": (116.33068263, 28.02631031, -625.69, -45.95, 1.16),
    "Fomalhaut": (344.41177323, -29.62183701, 329.22, -164.22, 1.17),
    "Deneb": (310.3579727, 45.28033423, 1.56, 1.55, 1.25),
    "Mimosa": (191.93049537, -59.68873246, -48.24, -12.82, 1.25),
    "Regulus": (152.09358075, 11.96719513, -249.4, 4.91, 1.36),
}


def check_stars(observer: Observer, window: TimeWindow) -> list[Sighting]:
    """Find which bright stars you could see, assuming no clouds"""
    moments = window.samples(STEP)
    times = timescale().from_datetimes(moments)
    here = observer.in_solar_system.at(times)
    limit = faintest_visible(observer.sun_altitude(times))

    sightings = []
    for name, (_, _, _, _, magnitude) in STARS.items():
        altitude, azimuth, _ = here.observe(star(name)).apparent().altaz()
        altitude, azimuth = altitude.degrees, azimuth.degrees
        visible = (altitude >= MIN_ALTITUDE) & (magnitude <= limit)
        brightness = np.full(len(moments), magnitude)
        sightings += find_sightings(name, moments, visible, altitude, azimuth, brightness)
    return brightest_first(sightings)


def star(name: str) -> Star:
    right_ascension, declination, drift_ra, drift_dec, _ = STARS[name]
    return Star(
        ra_hours=right_ascension / 15,
        dec_degrees=declination,
        ra_mas_per_year=drift_ra,
        dec_mas_per_year=drift_dec,
        epoch=CATALOG_EPOCH,
    )
