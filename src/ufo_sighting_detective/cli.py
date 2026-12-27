"""The sky-check command, which prints what you could see from a place and time"""

import argparse
from datetime import datetime
from zoneinfo import ZoneInfo

from .observer import Observer, TimeWindow, timescale
from .planets import SUNRISE, check_planets
from .satellites import check_satellites, load_tles
from .stars import check_stars


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="sky-check", description="List what was visible in the sky at a place and time."
    )
    parser.add_argument("--lat", type=float, required=True, help="latitude, north is positive")
    parser.add_argument("--lon", type=float, required=True, help="longitude, east is positive")
    parser.add_argument("--time", required=True, help="local time, like '2023-03-01 18:30'")
    parser.add_argument("--tz", required=True, help="time zone, like America/Los_Angeles")
    parser.add_argument(
        "--margin", type=float, default=30, help="minutes to check either side (default: 30)"
    )
    parser.add_argument("--tle", help="file of satellite orbits from around that date")
    args = parser.parse_args(argv)
    try:
        args.window = TimeWindow.around_local(args.time, args.tz, args.margin)
        args.observer = Observer(args.lat, args.lon)
        args.satellites = load_tles(args.tle) if args.tle else None
    except (ValueError, OSError) as error:
        parser.error(str(error))
    args.zone = ZoneInfo(args.tz)
    return args


def main(argv=None) -> None:
    args = parse_args(argv)

    def clock(moment: datetime, style: str = "%H:%M") -> str:
        return moment.astimezone(args.zone).strftime(style)

    day = "%Y-%m-%d %H:%M"
    print(f"Sky from {clock(args.window.start, day)} to {clock(args.window.end, day)} ({args.tz})")

    for title, check in {"Moon and planets": check_planets, "Bright stars": check_stars}.items():
        print(f"\n{title}")
        sightings = check(args.observer, args.window)
        for s in sightings:
            brightness = "" if s.magnitude is None else f", magnitude {s.magnitude:.1f}"
            sun = args.observer.sun_altitude(timescale().from_datetime(s.start))
            hint = " (hard to spot in daylight)" if s.name == "Venus" and sun > SUNRISE else ""
            print(
                f"  {s.name:<14} {clock(s.start)}-{clock(s.end)}  "
                f"{s.direction}, {s.start_altitude:.0f}° up{brightness}{hint}"
            )
        if not sightings:
            print("  None visible")

    print("\nSatellites")
    if args.satellites is None:
        print("  Not checked (use --tle to add orbit data)")
    else:
        result = check_satellites(args.observer, args.window, args.satellites)
        for p in result.passes:
            print(
                f"  {p.name:<24} {clock(p.start, '%H:%M:%S')}-{clock(p.end, '%H:%M:%S')}  "
                f"{p.path}, {p.start_altitude:.0f}° to {p.end_altitude:.0f}° up, "
                f"peak {p.peak_altitude:.0f}°"
            )
            print(f"    Start: {p.beginning}")
            print(f"    End: {p.ending}")
        if not result.passes:
            print("  No sunlit passes found")
        print(f"  Checked {result.checked} of {len(args.satellites)}")
        if result.stale:
            print(f"  Skipped {len(result.stale)}: orbit data more than 7 days from this date")
        if result.failed:
            print(f"  Skipped {len(result.failed)}: orbit could not be calculated")
        print("  Listed satellites were sunlit, but some may have been too faint to notice.")

    print("\nThis assumes clear skies. Weather is not checked.")


if __name__ == "__main__":
    main()
