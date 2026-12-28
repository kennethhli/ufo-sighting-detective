import { useLayoutEffect, useRef } from "react";
import type { Sky } from "./api";
import { facing, HEIGHT, HORIZON, layout, light, place, readable, WIDTH } from "./sky";

const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

export default function SkyMap({ sky, answer }: { sky: Sky; answer: string | null }) {
  const center = facing(sky, answer);
  const scroller = useRef<HTMLDivElement>(null);

  // The map is wider than a phone, so start in the middle where the answer is
  useLayoutEffect(() => {
    const box = scroller.current;
    if (box) box.scrollLeft = (box.scrollWidth - box.clientWidth) / 2;
  }, [sky, center]);

  const late = sky.objects.filter((o) => o.shown_at);
  const lateAnswer = late.find((o) => o.name === answer);
  const time = light(sky.sun_altitude);
  const listed = sky.objects.map((o) => `${o.name}, ${Math.round(o.altitude)}° up`).join("; ");

  return (
    <figure className="sky">
      <div ref={scroller} className="sky-scroll" tabIndex={0} role="group" aria-label="Sky map">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className={time}
          role="img"
          aria-label={`Visible in the sky: ${listed || "nothing the sky check covers"}`}
        >
          <defs>
            <linearGradient id={`air-${time}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" className="air-high" />
              <stop offset="1" className="air-low" />
            </linearGradient>
          </defs>
          <rect width={WIDTH} height={HORIZON} fill={`url(#air-${time})`} />
          {[30, 60].map((height) => {
            const { y } = place(0, height, center);
            return (
              <g key={height} className="guide">
                <line x1="0" x2={WIDTH} y1={y} y2={y} />
                <text x="8" y={y - 6}>
                  {height}° up
                </text>
              </g>
            );
          })}
          {layout(sky, answer).map(({ object, chosen, x, y, radius, flip, textX, textY }) => (
            <g key={object.name} className={`${object.kind}${chosen ? " chosen" : ""}`}>
              {chosen && <circle className="ring" cx={x} cy={y} r={radius + 8} />}
              <circle className="dot" cx={x} cy={y} r={radius} />
              <text x={textX} y={textY + 5} textAnchor={flip ? "end" : "start"}>
                {object.name}
              </text>
            </g>
          ))}
          <rect className="ground" y={HORIZON} width={WIDTH} height={HEIGHT - HORIZON} />
          {COMPASS.map((name, i) => {
            // The point right behind you would land on the edge and get cut off
            if ((i * 45 - center + 540) % 360 === 0) return null;
            return (
              <text key={name} className="compass" x={place(i * 45, 0, center).x} y={HORIZON + 32}>
                {name}
              </text>
            );
          })}
        </svg>
      </div>
      <figcaption>
        The whole sky at {readable(sky.local_time)} ({sky.timezone.replaceAll("_", " ")}), as if
        you turned in a full circle.
        {sky.objects.length === 0 && " Nothing the sky check covers was visible."}
        {lateAnswer &&
          ` ${answer} is shown at ${readable(lateAnswer.shown_at!)}, the closest time it was visible.`}
        {late.length > (lateAnswer ? 1 : 0) &&
          ` ${lateAnswer ? "Some others" : "Some objects"} weren't visible at that exact minute, so they're shown at the closest time they were.`}
      </figcaption>
    </figure>
  );
}
