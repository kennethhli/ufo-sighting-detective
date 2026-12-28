import type { Sky, SkyObject } from "./api";

export const WIDTH = 1000;
export const HEIGHT = 400;
export const HORIZON = 350;
const TOP = 24;

/** Which way to face, so the answer ends up in the middle */
export function facing(sky: Sky, answer: string | null): number {
  const target = sky.objects.find((o) => o.name === answer) ?? sky.objects[0];
  // Snap to a compass point so the labels along the bottom stay tidy
  return target ? (Math.round(target.azimuth / 45) * 45) % 360 : 180;
}

/** Unroll the whole sky: compass direction goes across, height goes up */
export function place(azimuth: number, altitude: number, center: number) {
  const turn = ((((azimuth - center + 180) % 360) + 360) % 360) - 180;
  return {
    x: WIDTH / 2 + (turn / 360) * WIDTH,
    y: HORIZON - (altitude / 90) * (HORIZON - TOP),
  };
}

/** Brighter things get bigger dots */
export function size(object: SkyObject): number {
  if (object.magnitude === null) return 13;
  return Math.max(2, Math.min(8, 4.5 - object.magnitude));
}

type Box = { left: number; right: number; top: number; bottom: number };

const overlap = (a: Box, b: Box) =>
  a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

/** Where each dot and its name go, moving names around so nothing gets covered */
export function layout(sky: Sky, answer: string | null) {
  const center = facing(sky, answer);
  // The answer goes first so it always gets the best spot
  const dots = sky.objects
    .toSorted((a, b) => +(b.name === answer) - +(a.name === answer))
    .map((object) => {
      const chosen = object.name === answer;
      const radius = size(object);
      const { x, y } = place(object.azimuth, object.altitude, center);
      const edge = radius + (chosen ? 9 : 1);
      const box = { left: x - edge, right: x + edge, top: y - edge, bottom: y + edge };
      return { object, chosen, radius, x, y, edge, box };
    });

  const names: Box[] = [];
  return dots.map(({ box, edge, ...dot }) => {
    const width = dot.object.name.length * (dot.chosen ? 12 : 9);
    const spots = [0, 20, -20, 40, -40, 60, -60].flatMap((nudge) =>
      [false, true].map((flip) => {
        const textX = flip ? dot.x - edge - 5 : dot.x + edge + 5;
        const textY = dot.y + nudge;
        const left = flip ? textX - width : textX;
        return { flip, textX, textY, left, right: left + width, top: textY - 9, bottom: textY + 9 };
      }),
    );
    const fits = spots.filter((s) => s.left > 0 && s.right < WIDTH && s.top > 0);
    const clear = fits.find(
      (s) =>
        s.bottom < HORIZON + 5 &&
        !names.some((name) => overlap(s, name)) &&
        !dots.some((other) => other.box !== box && overlap(s, other.box)),
    );
    const spot = clear ?? fits[0] ?? spots[0]!;
    names.push(spot);
    return { ...dot, flip: spot.flip, textX: spot.textX, textY: spot.textY };
  });
}

export function light(sunAltitude: number): "day" | "twilight" | "night" {
  if (sunAltitude > -0.833) return "day";
  return sunAltitude > -12 ? "twilight" : "night";
}

/** "1948-03-07 20:55" becomes "Mar 7, 1948, 8:55 PM", exactly as written with no zone changes */
export function readable(time: string): string {
  const moment = new Date(`${time.replace(" ", "T").slice(0, 16)}Z`);
  if (Number.isNaN(moment.getTime())) return time;
  return moment.toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  });
}
