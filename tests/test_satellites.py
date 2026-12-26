from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ufo_sighting_detective import Observer, TimeWindow, check_satellites, load_tles
from ufo_sighting_detective.observer import timescale
from ufo_sighting_detective.satellites import _beginning, _ending

TLE = Path(__file__).parent / "fixtures" / "iss_2026-12-25.tle"
PARIS = Observer(48.8566, 2.3522)
MARGIN = timedelta(minutes=30)
MORNING = TimeWindow.around(datetime(2026, 12, 26, 5, 43, tzinfo=UTC), MARGIN)


@pytest.fixture
def station():
    return load_tles(TLE)


# NASA's own numbers for the station, which don't come from our orbit file
@pytest.mark.parametrize(
    ("day", "hour", "minute", "azimuth", "altitude"),
    [
        (26, 5, 42, 91.205897, 60.834592),
        (26, 5, 43, 102.875846, 30.165333),
        (26, 5, 44, 105.466518, 16.629117),
        (27, 6, 30, 200.113335, 36.766936),
        (27, 6, 32, 150.146156, 16.096375),
    ],
)
def test_position_matches_nasa(station, day, hour, minute, azimuth, altitude):
    time = timescale().utc(2026, 12, day, hour, minute)
    alt, az, _ = (station[0] - PARIS.topos).at(time).altaz()
    assert alt.degrees == pytest.approx(altitude, abs=0.5)
    assert az.degrees == pytest.approx(azimuth, abs=0.5)


def test_finds_a_visible_pass(station):
    result = check_satellites(PARIS, MORNING, station)
    [found] = result.passes
    assert (found.name, found.catalog_number) == ("ISS (ZARYA)", 25544)
    assert found.start < found.peak < found.end
    assert found.peak_altitude > 75
    assert found.path == "NW to E"
    # It was in Earth's shadow until it was nearly overhead, then slid down to the east
    assert found.start_altitude > 70
    assert "came out of Earth's shadow" in found.beginning
    assert found.end_altitude == pytest.approx(10, abs=1)
    assert "sank below 10" in found.ending
    assert timedelta(minutes=2) < found.duration < timedelta(minutes=6)
    assert result.checked == 1


def test_ignores_passes_in_daylight(station):
    noon = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    assert check_satellites(PARIS, TimeWindow.around(noon, 4 * MARGIN), station).passes == []


def test_ignores_satellites_in_earths_shadow(station):
    # The station does fly over around midnight, but it's in Earth's shadow
    window = TimeWindow.around(datetime(2026, 12, 27, 0, 0, tzinfo=UTC), 6 * MARGIN)
    times = timescale().from_datetimes(window.samples(timedelta(seconds=10)))
    altitude = (station[0] - PARIS.topos).at(times).altaz()[0].degrees
    overhead = altitude.max() > 10
    assert overhead, "pick a window with a pass, or this test proves nothing"
    assert check_satellites(PARIS, window, station).passes == []


@pytest.mark.parametrize("days", [-20, 20])
def test_old_orbit_data_is_reported_not_used(station, days):
    window = TimeWindow.around(datetime(2026, 12, 26, 5, 43, tzinfo=UTC) + timedelta(days), MARGIN)
    result = check_satellites(PARIS, window, station)
    assert (result.passes, result.checked, result.stale) == ([], 0, ["ISS (ZARYA)"])


def test_reads_records_without_names(tmp_path):
    path = tmp_path / "bare.tle"
    path.write_text("\n".join(TLE.read_text().splitlines()[1:]))
    assert load_tles(path)[0].name == "Satellite 25544"


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda text: "", "no satellites"),
        (lambda text: text.replace("51.6324", "51.6325"), "damaged"),
        (lambda text: "\n".join(text.splitlines()[:2]), "no matching line 2"),
        (lambda text: text + "LOST SATELLITE\n", "no orbit lines"),
    ],
)
def test_rejects_bad_files(tmp_path, damage, message):
    path = tmp_path / "bad.tle"
    path.write_text(damage(TLE.read_text()))
    with pytest.raises(ValueError, match=message):
        load_tles(path)


def test_says_when_a_pass_is_cut_off_by_the_window(station):
    middle = datetime(2026, 12, 26, 5, 43, tzinfo=UTC)
    [found] = check_satellites(
        PARIS, TimeWindow.around(middle, timedelta(seconds=30)), station
    ).passes
    assert "already visible" in found.beginning
    assert "still visible" in found.ending


@pytest.mark.parametrize(
    ("up", "dark", "beginning", "ending"),
    [
        ([0, 1, 0], [1, 1, 1], "climbed", "sank"),
        ([1, 1, 1], [0, 1, 0], "dark enough", "too bright"),
        ([1, 1, 1], [1, 1, 1], "came out of Earth's shadow", "went into Earth's shadow"),
    ],
)
def test_explains_why_a_pass_starts_and_ends(up, dark, beginning, ending):
    assert beginning in _beginning(1, up, dark)
    assert ending in _ending(1, up, dark)
