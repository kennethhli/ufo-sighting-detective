import { type FormEvent, useEffect, useRef, useState } from "react";
import { type Example, getExamples, investigate, type Sky, type Verdict } from "./api";
import { readable } from "./sky";
import SkyMap from "./SkyMap";

const MAX_LENGTH = 2000;

type Case = {
  report: string;
  skies: Sky[];
  verdict: Verdict | null;
  error: string | null;
  example: Example | null;
};

/** The saved answers use the tool's code name, so swap in plain words */
const plain = (text: string) =>
  text.replace(/^check_sky/, "The sky check").replaceAll("check_sky", "the sky check");

function headline({ verdict, object }: Verdict): string {
  if (verdict === "identified") return `Probably ${object}`;
  if (verdict === "unchecked") {
    return object === "something else" ? "Something we can't check" : `Best guess: ${object}`;
  }
  return verdict === "unexplained" ? "Unexplained" : "Not enough to go on";
}

export default function App() {
  const [report, setReport] = useState("");
  const [examples, setExamples] = useState<Example[]>([]);
  const [examplesProblem, setExamplesProblem] = useState("");
  const [current, setCurrent] = useState<Case | null>(null);
  const running = useRef<AbortController | null>(null);
  const result = useRef<HTMLElement>(null);
  const busy = current !== null && !current.verdict && !current.error;

  useEffect(() => {
    getExamples().then(setExamples, (problem: Error) => setExamplesProblem(problem.message));
    return () => running.current?.abort();
  }, []);

  // Bring the case into view when it opens, and again when there's a verdict to read
  useEffect(() => {
    if (current) result.current?.scrollIntoView({ block: "start" });
  }, [current?.report, current?.verdict]);

  function open(example: Example) {
    running.current?.abort();
    const { report, skies, verdict } = example;
    setCurrent({ report, skies, verdict, error: null, example });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !report.trim()) return;
    const controller = new AbortController();
    running.current = controller;
    const update = (change: (old: Case) => Case) => {
      // Ignore a case the visitor has already moved on from
      if (running.current === controller && !controller.signal.aborted) {
        setCurrent((old) => old && change(old));
      }
    };
    setCurrent({ report, skies: [], verdict: null, error: null, example: null });
    let finished = false;
    try {
      for await (const step of investigate(report, controller.signal)) {
        if (step.type === "sky") update((old) => ({ ...old, skies: [...old.skies, step.sky] }));
        if (step.type === "verdict") update((old) => ({ ...old, verdict: step.verdict }));
        if (step.type === "error") update((old) => ({ ...old, error: step.message }));
        if (step.type !== "sky") finished = true;
      }
      if (!finished) throw new Error("The connection dropped before the case was finished.");
    } catch (problem) {
      const message =
        problem instanceof TypeError ? "Couldn't reach the site." : (problem as Error).message;
      update((old) => ({ ...old, error: message }));
    }
  }

  return (
    <>
      <header>
        <h1>UFO Sighting Detective</h1>
        <p>Tell it what you saw. It checks what was really in the sky and works out what it was.</p>
      </header>
      <main>
        <form onSubmit={submit}>
          <label htmlFor="report">What did you see?</label>
          <p id="hint">
            Include the place, date, and time. Direction, height, and how long it lasted help too.
          </p>
          <textarea
            id="report"
            aria-describedby="hint privacy"
            rows={5}
            maxLength={MAX_LENGTH}
            value={report}
            onChange={(event) => setReport(event.target.value)}
            placeholder="A very bright light low in the west over Denver on March 1, 2023, around 6:30 PM. It didn't move, and it was still there 20 minutes later."
          />
          <div className="send">
            <button type="submit" disabled={busy || !report.trim()}>
              {busy ? "Investigating…" : "Investigate"}
            </button>
            <p id="privacy">Your report is sent to Claude, an AI. Leave out names and addresses.</p>
          </div>
        </form>

        <section aria-labelledby="examples">
          <h2 id="examples">Or open a real Air Force case</h2>
          {examplesProblem && <p role="alert">{examplesProblem}</p>}
          <ul className="examples">
            {examples.map((example) => (
              <li key={example.id}>
                <button
                  type="button"
                  aria-pressed={current?.example?.id === example.id}
                  onClick={() => open(example)}
                >
                  {example.title}
                  <span>{example.report.match(/\w+ \d+, 19\d\d/)?.[0]}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        {current && (
          <article ref={result} aria-busy={busy}>
            <blockquote>{current.report}</blockquote>
            <div aria-live="polite">
              <Findings current={current} busy={busy} />
            </div>
          </article>
        )}
      </main>
      <footer>
        It assumes clear skies, and it can't check planes, balloons, meteors, or satellites here. In
        testing it agreed with the Air Force on 8 of 19 new cases, so treat its answers as leads.{" "}
        <a href="https://github.com/kennethhli/ufo-sighting-detective">See the code and tests</a>
      </footer>
    </>
  );
}

function Findings({ current, busy }: { current: Case; busy: boolean }) {
  const { skies, verdict, error, example } = current;
  const answer = verdict?.verdict === "identified" ? verdict.object : null;
  // If it looked more than once, show the sky that has the answer in it
  const sky = skies.findLast((s) => s.objects.some((o) => o.name === answer)) ?? skies.at(-1);

  return (
    <>
      {!example && (
        <ol className="steps">
          <li>{skies.length || !busy ? "Read the report" : "Reading the report…"}</li>
          {skies.map((s, i) => (
            <li key={i}>
              Checked the sky at {readable(s.local_time)}, {s.margin_minutes} minutes either side
            </li>
          ))}
          {busy && skies.length > 0 && <li>Comparing the report with the sky…</li>}
        </ol>
      )}
      {sky && <SkyMap sky={sky} answer={answer} />}
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      {verdict && (
        <div className="verdict">
          <h2>{headline(verdict)}</h2>
          {verdict.verdict !== "not_enough_information" && (
            <p className="confidence">{verdict.confidence}% confident</p>
          )}
          <p className="summary">{plain(verdict.summary)}</p>
          {verdict.evidence.length > 0 && (
            <>
              <h3>Evidence</h3>
              <ul>
                {verdict.evidence.map((item) => (
                  <li key={item}>{plain(item)}</li>
                ))}
              </ul>
            </>
          )}
          {verdict.ruled_out.length > 0 && (
            <>
              <h3>Ruled out</h3>
              <ul>
                {verdict.ruled_out.map((item) => (
                  <li key={item.object}>
                    <strong>{item.object}.</strong> {plain(item.reason)}
                  </li>
                ))}
              </ul>
            </>
          )}
          {example && (
            <p className="official">
              The Air Force's answer: <strong>{example.air_force}</strong>.{" "}
              <a href={example.source}>Read the original file</a>. The detective's answer was saved
              from our test on December 27, 2026, and the report is our summary of the file.
            </p>
          )}
        </div>
      )}
    </>
  );
}
