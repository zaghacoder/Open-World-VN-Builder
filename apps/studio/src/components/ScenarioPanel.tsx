import { useEffect, useState } from "react";
import { invoke } from "../api";
import type { ProjectSnapshot } from "../types";

type Scenario = {
  name: string;
  path: string;
  valid: boolean;
  error: string | null;
  steps: number;
  description: string;
  baseline: string | null;
};

type Failure = { index?: number; label?: string; message: string };

type Comparison = {
  equal: boolean;
  differences: Array<{ path: string; expected: unknown; actual: unknown }>;
  groups: Array<{ group: string; differences: number }>;
};

type Run = {
  ok: boolean;
  errors: string[];
  durationSeconds: number;
  tracePath: string | null;
  savedBaseline: boolean;
  sdk: { version: string; root: string };
  outcome: {
    ok: boolean;
    failures: Failure[];
    steps: Array<{ label: string; ok: boolean; expected?: boolean }>;
    assertions: Array<{ label: string; path: string; passed: boolean; actual: unknown; expected: unknown; comparison: string }>;
    final: Record<string, any> | null;
    comparison: Comparison | null;
  };
};

type ComparisonResult = { equal: boolean; differences: Comparison["differences"]; groups: Comparison["groups"]; expected: string; actual: string };

function show(value: unknown): string {
  return value === undefined ? "undefined" : JSON.stringify(value);
}

export default function ScenarioPanel({
  snapshot,
  sdkPath,
  canUseSdk,
  customCode,
  confirmCustomCode,
}: {
  snapshot: ProjectSnapshot;
  sdkPath: string;
  canUseSdk: boolean;
  customCode: string[];
  confirmCustomCode: (action: string, files?: string[]) => boolean;
}) {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [path, setPath] = useState<string>("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [comparison, setComparison] = useState<ComparisonResult | null>(null);

  const load = async () => {
    setError(null);
    try {
      const result = await invoke<{ scenarios: Scenario[] }>("scenario.list");
      setScenarios(result.scenarios);
      setSelected((current) => current || result.scenarios[0]?.name || "");
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  useEffect(() => {
    setRun(null);
    setComparison(null);
    setMessage(null);
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot.root]);

  const chosen = scenarios.find((item) => item.name === selected) || null;

  const validate = async () => {
    if (!selected && !path) {
      setError("Choose a scenario or type a path first.");
      return;
    }
    setBusy("validate");
    setError(null);
    setMessage(null);
    setRun(null);
    setComparison(null);
    try {
      const result = await invoke<{ name: string; steps: number; path: string }>("scenario.validate", {
        name: selected || path,
      });
      setMessage(`${result.name} is valid: ${result.steps} steps`);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const execute = async (saveBaseline: boolean) => {
    if (!selected && !path) {
      setError("Choose a scenario or type a path first.");
      return;
    }
    if (saveBaseline && chosen?.baseline && !window.confirm(`Overwrite the saved baseline ${chosen.baseline}?`)) {
      return;
    }
    if (!confirmCustomCode("Running a scenario", customCode)) return;
    setBusy(saveBaseline ? "baseline" : "run");
    setError(null);
    setMessage(null);
    setComparison(null);
    try {
      const result = await invoke<Run>("scenario.run", {
        name: selected || path,
        sdk: sdkPath,
        saveBaseline,
        ...(customCode.length ? { acknowledgeCustomCode: true } : {}),
      });
      setRun(result);
      if (!result.ok) setError(result.errors[0] || "The scenario did not complete");
      await load();
    } catch (caught) {
      setRun(null);
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const compare = async () => {
    setBusy("compare");
    setError(null);
    try {
      const result = await invoke<ComparisonResult>("scenario.compare", {
        name: selected || path,
        ...(run?.tracePath ? { actual: run.tracePath } : {}),
      });
      setComparison(result);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const outcome = run?.outcome || null;
  const diff = comparison || outcome?.comparison || null;

  return (
    <section className="panel span-2 scenario-panel">
      <div className="panel-head">
        <div>
          <h2>Scenarios</h2>
          <span className="muted">
            Scripted playthroughs with assertions and checkpoints, replayed against the real SDK
          </span>
        </div>
        <span className={"pill " + (chosen?.baseline ? "good" : "")}>
          {scenarios.filter((item) => item.baseline).length}/{scenarios.length} baseline(s)
        </span>
      </div>
      {scenarios.length > 0 ? (
        <div className="catalog-list">
          {scenarios.map((item) => (
            <button
              type="button"
              className={"catalog-chip " + (item.name === selected ? "active" : "")}
              key={item.path}
              title={item.valid ? item.path : item.error || item.path}
              onClick={() => {
                setSelected(item.name);
                setPath("");
                setRun(null);
                setComparison(null);
                setError(null);
                setMessage(null);
              }}
            >
              {item.name} · {item.steps} steps{item.valid ? "" : " · invalid"}
            </button>
          ))}
        </div>
      ) : (
        <p className="muted">
          No scenarios yet. Add a JSON playthrough under <code>scenarios/</code>; the CLI validates it with{" "}
          <code>owvn scenario validate</code>.
        </p>
      )}
      <div className="sdk-row">
        <input
          value={path}
          onChange={(event) => {
            setPath(event.target.value);
            if (event.target.value) setSelected("");
          }}
          placeholder="scenarios/fourteen-days.json"
          spellCheck={false}
        />
        <button className="button" onClick={() => void validate()} disabled={Boolean(busy) || (!selected && !path)}>
          {busy === "validate" ? "Validating…" : "Validate"}
        </button>
        <button
          className="button primary"
          onClick={() => void execute(false)}
          disabled={Boolean(busy) || !canUseSdk || (!selected && !path)}
        >
          {busy === "run" ? "Running…" : "Run scenario"}
        </button>
        <button
          className="button"
          onClick={() => void execute(true)}
          disabled={Boolean(busy) || !canUseSdk || (!selected && !path)}
        >
          {busy === "baseline" ? "Saving…" : "Run and save baseline"}
        </button>
        <button
          className="button"
          onClick={() => void compare()}
          disabled={Boolean(busy) || !chosen?.baseline}
          title={chosen?.baseline ? "Compare the last run with the saved baseline" : "Save a baseline first"}
        >
          {busy === "compare" ? "Comparing…" : "Compare to baseline"}
        </button>
      </div>
      {selected && chosen && <p className="muted mono small-note">{chosen.path}</p>}
      {!canUseSdk && <p className="muted small-note">Set a Ren'Py SDK path above to run scenarios.</p>}
      {outcome && (
        <div className="scenario-result">
          <div className="audit-head">
            <strong className={run?.ok && outcome.ok ? "good-text" : "bad-text"}>
              {run?.ok && outcome.ok ? "Scenario passed" : "Scenario failed"}
            </strong>
            <span className="muted">
              {outcome.steps.length} step(s) · {outcome.assertions.length} assertion(s) ·{" "}
              {(run?.durationSeconds || 0).toFixed(1)}s
              {run?.savedBaseline ? " · baseline saved" : ""}
            </span>
          </div>
          {outcome.failures.slice(0, 8).map((failure, index) => (
            <p className="preview-warning" key={`failure-${index}`}>
              {failure.label ? failure.label + ": " : ""}
              {failure.message}
            </p>
          ))}
          {outcome.final && (
            <p className="muted small-note mono">
              Day {show(outcome.final.day)} · minute {show(outcome.final.minute)} ·{" "}
              {show(outcome.final.location)} · money {show(outcome.final.money)}
            </p>
          )}
          {diff && (
            <div className="scenario-diff">
              <div className="preview-counts">
                <span className={diff.equal ? "good-text" : "bad-text"}>
                  {diff.equal ? "Matches the baseline" : `${diff.differences.length} field(s) differ`}
                </span>
                {diff.groups.slice(0, 6).map((group) => (
                  <span key={group.group}>
                    {group.group}: {group.differences}
                  </span>
                ))}
              </div>
              {diff.differences.slice(0, 25).map((item) => (
                <p className="preview-warning" key={item.path}>
                  <code>{item.path}</code>: expected {show(item.expected)}, actual {show(item.actual)}
                </p>
              ))}
              {diff.differences.length > 25 && (
                <p className="muted small-note">{diff.differences.length - 25} more difference(s) not shown.</p>
              )}
            </div>
          )}
        </div>
      )}
      {error && <p className="alert error">{error}</p>}
      {message && <p className="alert ok">{message}</p>}
    </section>
  );
}
