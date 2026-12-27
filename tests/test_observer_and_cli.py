from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from ufo_sighting_detective import Observer, TimeWindow
from ufo_sighting_detective.cli import main
from ufo_sighting_detective.observer import compass

TLE = Path(__file__).parent / "fixtures" / "iss_2026-12-25.tle"
PARIS_ARGS = ["--lat", "48.8566", "--lon", "2.3522", "--tz", "Europe/Paris"]
NOW = datetime(2024, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("place", [(91, 0), (0, 181), (float("nan"), 0)])
def test_rejects_impossible_places(place):
    with pytest.raises(ValueError):
        Observer(*place)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (NOW, NOW),
        (NOW, NOW + timedelta(days=2)),
        (NOW.replace(tzinfo=None), NOW.replace(tzinfo=None) + timedelta(hours=1)),
        (NOW.replace(year=1850), NOW.replace(year=1850) + timedelta(hours=1)),
    ],
)
def test_rejects_bad_windows(start, end):
    with pytest.raises(ValueError):
        TimeWindow(start, end)


def test_window_length_survives_daylight_saving_change():
    zone = ZoneInfo("America/Los_Angeles")
    window = TimeWindow(
        datetime(2024, 3, 10, 1, 0, tzinfo=zone), datetime(2024, 3, 10, 4, 0, tzinfo=zone)
    )
    moments = window.samples(timedelta(hours=1))
    assert moments[-1] - moments[0] == timedelta(hours=2)


@pytest.mark.parametrize(("degrees", "name"), [(0, "N"), (359, "N"), (46, "NE"), (180, "S")])
def test_compass(degrees, name):
    assert compass(degrees) == name


def test_cli_shows_local_times(capsys):
    main([*PARIS_ARGS, "--time", "2026-12-26 06:43", "--tle", str(TLE)])
    output = capsys.readouterr().out
    assert "ISS (ZARYA)" in output
    assert "06:41:" in output
    assert "Checked 1 of 1" in output


def test_cli_says_when_satellites_were_not_checked(capsys):
    main([*PARIS_ARGS, "--time", "2020-12-21 17:45"])
    output = capsys.readouterr().out
    assert "Jupiter" in output
    assert "Not checked" in output


def test_cli_says_venus_is_hard_to_spot_in_daylight(capsys):
    fresno = ["--lat", "36.7378", "--lon", "-119.7871", "--tz", "America/Los_Angeles"]
    main([*fresno, "--time", "2023-03-01 14:00"])
    assert "magnitude -3.9 (hard to spot in daylight)" in capsys.readouterr().out
    main([*fresno, "--time", "2023-03-01 18:30"])
    assert "hard to spot" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra",
    [
        ["--time", "last tuesday"],
        ["--time", "2020-12-21 17:45", "--margin", "-5"],
        ["--time", "2020-12-21 17:45", "--margin", "nan"],
        ["--time", "2020-12-21 17:45", "--tz", "Mars/Crater"],
        ["--time", "2020-12-21 17:45", "--tle", "missing.tle"],
    ],
)
def test_cli_rejects_bad_input(extra, capsys):
    with pytest.raises(SystemExit) as stopped:
        main([*PARIS_ARGS, *extra])
    assert stopped.value.code == 2


@pytest.mark.parametrize(
    ("name", "hours"), [("UTC-6", -6), ("UTC+5:30", 5.5), ("UTC-03:30", -3.5), ("UTC", 0)]
)
def test_fixed_offsets(name, hours):
    window = TimeWindow.around_local("1949-05-06 21:00", name, 10)
    assert window.start.utcoffset() == timedelta(hours=hours)


@pytest.mark.parametrize("name", ["UTC-15", "UTC+99", "UTC-6:75", "UTC6", "UTC-", "CDT-ish", ""])
def test_rejects_unknown_zones(name):
    with pytest.raises(ValueError, match="Unknown time zone"):
        TimeWindow.around_local("1949-05-06 21:00", name, 10)
