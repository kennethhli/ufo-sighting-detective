# UFO Sighting Detective

Explains UFO sightings by checking what was actually in the sky.

## Check the sky

You'll need [uv](https://docs.astral.sh/uv/). Then:

```bash
uv sync
uv run sky-check --lat 48.8566 --lon 2.3522 --time "2020-12-21 17:45" --tz Europe/Paris
```

That's Paris on the night Jupiter and Saturn nearly touched:

```
Moon and planets
  Moon           17:15-18:15  SE, 31° up
  Jupiter        17:34-18:15  SW, 13° up, magnitude -2.0
  Mars           17:34-18:15  SE, 39° up, magnitude -0.5
  Saturn         17:34-18:15  SW, 13° up, magnitude 0.7

Bright stars
  Vega           17:34-18:15  W, 45° up, magnitude 0.0
  Capella        17:34-18:15  NE, 29° up, magnitude 0.1
  ...
```

People rarely remember the exact minute they saw something, so it looks 30 minutes either side. Use `--margin` to change that.

If you know the exact clock, `--tz` also takes an offset, like `UTC-6` for Central Standard Time.

## Adding satellites

Satellite orbits shift all the time, so you need orbit data (a TLE file) from within a week of the sighting. There's one for the space station in this repo:

```bash
uv run sky-check --lat 48.8566 --lon 2.3522 --time "2026-12-26 06:43" --tz Europe/Paris \
  --tle tests/fixtures/iss_2026-12-25.tle
```

Get current orbits from [CelesTrak](https://celestrak.org/NORAD/elements/), or older ones from [Space-Track](https://www.space-track.org) with a free account.

You can only see a satellite when it's in sunlight and you're in the dark, so those are the only passes it lists.

## Investigate a report

Describe what someone saw, with the place, date, and time:

```bash
uv run ufo-detective "A bright silent light appeared high over Paris, glided down to the east, and was gone in about three minutes. It was around 6:45 AM on December 26, 2026" \
  --tle tests/fixtures/iss_2026-12-25.tle
```

Claude reads the report, decides where and when to look, and runs the sky checker. Then it tells you what the person probably saw, what it ruled out, and what the case cost. If nothing fits, it says so. If it sounds more like a plane or a meteor, which it can't check, it tells you that's only a guess.

It can only name something the sky checker actually found. If it makes something up, the answer gets sent back.

You'll need a [Claude API key](https://platform.claude.com) in a file named `.env`:

```
ANTHROPIC_API_KEY=your-key-here
```

It uses Claude Haiku unless you pick another model with `--model`.

## Run the website

There's also a web page that shows the detective working, with a map of the sky it checked. You'll need [Node.js](https://nodejs.org) to build it:

```bash
npm --prefix web install
npm --prefix web run build
uv run ufo-web
```

Then open http://127.0.0.1:8000. The example cases use saved answers, so they work without an API key. New reports are limited to 5 a day per visitor and 50 a day in total. You can change those with `VISITOR_LIMIT` and `DAILY_LIMIT` in `.env`. Visitors are told apart by internet address, and saved addresses are cleared when the first report of a new day comes in.

The website doesn't check satellites.

## Can you trust it?

I checked it against [NASA's JPL Horizons](https://ssd.jpl.nasa.gov/horizons/). The Sun, Moon, and planets land within 0.02° of NASA's positions. The space station is within 0.5° when the orbit data is less than two days old.

Star positions come from the [Hipparcos catalog](https://heasarc.gsfc.nasa.gov/W3Browse/all/hipparcos.html) and match [Astropy](https://www.astropy.org) within 0.02°.

The detective is still a work in progress. In its first test, on 20 real UFO cases from the 1940s, it agreed with the Air Force on 7. After some fixes, it agreed on 8 of 19 new ones, which is too close to call an improvement. [Here's how it was tested and what it got wrong](evals/README.md).

It doesn't know everything, either:

- It assumes the sky was clear.
- It can't tell how bright a satellite was, so some may have been too faint to notice.
- It only knows the 21 brightest stars.
- It doesn't look at planes, meteors, or rocket launches.
- How bright a planet or star has to be to stand out at dusk, or how far Venus and the Moon have to be from the Sun in daylight, is a rule of thumb.
- Claude works out the coordinates from the place name, so a tiny town could be a bit off.

## Running the tests

```bash
uv run pytest
npm --prefix web test
```

The tests use pre-written replies instead of the real Claude, so they're free and don't need a key.
