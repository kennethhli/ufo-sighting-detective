export type SkyObject = {
  name: string;
  kind: "moon" | "planet" | "star";
  altitude: number;
  azimuth: number;
  magnitude: number | null;
  shown_at: string | null;
};

export type Sky = {
  local_time: string;
  timezone: string;
  latitude: number;
  longitude: number;
  margin_minutes: number;
  sun_altitude: number;
  objects: SkyObject[];
};

export type Verdict = {
  verdict: "identified" | "unchecked" | "unexplained" | "not_enough_information";
  object: string | null;
  confidence: number;
  summary: string;
  evidence: string[];
  ruled_out: { object: string; reason: string }[];
};

export type Example = {
  id: string;
  title: string;
  report: string;
  air_force: string;
  source: string;
  verdict: Verdict;
  skies: Sky[];
};

export type Step =
  | { type: "sky"; sky: Sky }
  | { type: "verdict"; verdict: Verdict }
  | { type: "error"; message: string };

export async function getExamples(): Promise<Example[]> {
  const response = await fetch("/api/examples");
  if (!response.ok) throw new Error("The example cases didn't load. Refresh to try again.");
  return response.json();
}

/** Investigate a report, handing over each step as the server sends it */
export async function* investigate(report: string, signal: AbortSignal): AsyncGenerator<Step> {
  const response = await fetch("/api/investigate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ report }),
    signal,
  });
  if (!response.ok || !response.body) {
    const problem = await response.json().catch(() => null);
    throw new Error(
      typeof problem?.detail === "string" ? problem.detail : "Something went wrong. Try again.",
    );
  }
  yield* readSteps(response.body);
}

/** Each step is a line of JSON, but lines can arrive in pieces */
export async function* readSteps(body: ReadableStream<Uint8Array>): AsyncGenerator<Step> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let waiting = "";
  while (true) {
    const { done, value } = await reader.read();
    waiting += decoder.decode(value, { stream: !done });
    const lines = waiting.split("\n");
    waiting = lines.pop() ?? "";
    for (const line of lines) if (line) yield JSON.parse(line);
    if (done) return;
  }
}
