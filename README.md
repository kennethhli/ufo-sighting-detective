# UFO Sighting Detective

Explains UFO sightings by checking what was actually in the sky.

## Try it

You'll need [uv](https://docs.astral.sh/uv/). Then:

```bash
uv sync
uv run sky-check --lat 48.8566 --lon 2.3522 --time "2020-12-21 17:45" --tz Europe/Paris
```

That's Paris on the night Jupiter and Saturn nearly touched:

```
Moon and planets
  Moon     17:15-18:15  SE, 31° up
  Jupiter  17:34-18:15  SW, 13° up, magnitude -2.0
  Mars     17:34-18:15  SE, 39° up, magnitude -0.5
  Saturn   17:34-18:15  SW, 13° up, magnitude 0.7
```

People rarely remember the exact minute they saw something, so it looks 30 minutes either side. Use `--margin` to change that.

## Adding satellites

Satellite orbits shift all the time, so you need orbit data (a TLE file) from within a week of the sighting. There's one for the space station in this repo:

```bash
uv run sky-check --lat 48.8566 --lon 2.3522 --time "2026-12-26 06:43" --tz Europe/Paris \
  --tle tests/fixtures/iss_2026-12-25.tle
```

Get current orbits from [CelesTrak](https://celestrak.org/NORAD/elements/), or older ones from [Space-Track](https://www.space-track.org) with a free account.

You can only see a satellite when it's in sunlight and you're in the dark, so those are the only passes it lists.

## Can you trust it?

I checked it against [NASA's JPL Horizons](https://ssd.jpl.nasa.gov/horizons/). The Sun, Moon, and planets land within 0.02° of NASA's positions. The space station is within 0.5° when the orbit data is less than two days old.

It doesn't know everything, though:

- It assumes the sky was clear.
- It can't tell how bright a satellite was, so some may have been too faint to notice.
- It doesn't look at stars, planes, meteors, or rocket launches.
- How bright a planet has to be to stand out at dusk is a rule of thumb.

## Running the tests

```bash
uv run pytest
```
