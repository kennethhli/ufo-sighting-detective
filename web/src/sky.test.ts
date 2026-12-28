import { expect, test } from "vitest";
import { readSteps, type Sky } from "./api";
import { facing, HORIZON, layout, light, place, readable, WIDTH } from "./sky";

const venus = {
  name: "Venus",
  kind: "planet" as const,
  altitude: 5,
  azimuth: 281,
  magnitude: -4.2,
  shown_at: null,
};
const sky = { objects: [venus] } as unknown as Sky;

test("faces the answer, or south when there's nothing up", () => {
  expect(facing(sky, "Venus")).toBe(270);
  expect(facing({ ...sky, objects: [] }, null)).toBe(180);
  expect(facing({ ...sky, objects: [{ ...venus, azimuth: 350 }] }, "Venus")).toBe(0);
});

test("puts directions in the right order, even across north", () => {
  expect(place(270, 0, 270)).toEqual({ x: WIDTH / 2, y: HORIZON });
  expect(place(10, 0, 0).x).toBeGreaterThan(place(350, 0, 0).x);
  expect(place(180, 60, 180).y).toBeLessThan(place(180, 30, 180).y);
});

test("keeps names apart when two planets are side by side", () => {
  const jupiter = { ...venus, name: "Jupiter", magnitude: -2.1 };
  const [first, second] = layout({ ...sky, objects: [jupiter, venus] }, "Venus");
  expect(first!.object.name).toBe("Venus");
  expect(first!.textY).toBe(first!.y);
  expect([second!.flip, second!.textY]).not.toEqual([first!.flip, first!.textY]);
});

test("doesn't put a name on top of another dot", () => {
  // Mars and Saturn the way they were over Smyrna, where Saturn used to cover up "Mars"
  const mars = { ...venus, name: "Mars", altitude: 63.9, azimuth: 126.7, magnitude: -0.9 };
  const saturn = { ...venus, name: "Saturn", altitude: 65.7, azimuth: 137.3, magnitude: 0.1 };
  const [first] = layout({ ...sky, objects: [mars, saturn, venus] }, null);
  expect(first!.object.name).toBe("Mars");
  expect(first!.flip || first!.textY !== first!.y).toBe(true);
});

test("knows day from night", () => {
  expect([10, -5, -30].map(light)).toEqual(["day", "twilight", "night"]);
});

test("shows the time as written", () => {
  expect(readable("1948-03-07 20:55").replace(/\s/g, " ")).toBe("Mar 7, 1948, 8:55 PM");
  expect(readable("around dinner")).toBe("around dinner");
});

test("reads steps that arrive in pieces", async () => {
  const bytes = new TextEncoder().encode('{"type":"error","message":"5° up"}\n{"type":"sky"}\n');
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
      controller.close();
    },
  });
  const steps = [];
  for await (const step of readSteps(body)) steps.push(step);
  expect(steps).toEqual([{ type: "error", message: "5° up" }, { type: "sky" }]);
});
