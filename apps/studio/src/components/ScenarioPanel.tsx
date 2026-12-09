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

type Source = {
  path: string;
  text: string;
  revision: string;
  name: string;
  description: string;
  steps: number;
};

type Preview = {
  valid: boolean;
  error: string | null;
  steps: number;
  kinds: Record<string, number>;
  baseline: string | null;
  changed: boolean;
  changes: boolean[];
  rename: string | null;
  name: string | null;
};

type Save = {
  path: string;
  name: string;
  steps: number;
  created: boolean;
  renamedFrom: string | null;
  baseline: string | null;
  backup: string | null;
  revision: string;
  text?: string;
};

function Editor({
  selected,
  scenarios,
  onSaved,
  onError,
  onMessage,
}: {
  selected: string;
  scenarios: Scenario[];
  onSaved: (path: string) => Promise<void>;
  onError: (message: string | null) => void;
  onMessage: (message: string | null) => void;
}) {
  const [text, setText] = useState("");
  const [base, setBase] = useState<Source | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const chosen = scenarios.find((item) => item.name === selected) || null;

  useEffect(() => {
    let live = true;
    setPreview(null);
    if (!chosen) {
      setBase(null);
      setText("");
      return;
    }
    void (async () => {
      try {
        const source = await invoke<Source>("scenario.source", { name: chosen.path });
        if (!live) return;
        setBase(source);
        setText(source.text);
      } catch (caught) {
        if (live) onError((caught as Error).message);
      }
    })();
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chosen?.path]);

  useEffect(() => {
    if (!base) return;
    const timer = window.setTimeout(() => {
      void invoke<Preview>("scenario.preview", { name: base.path, text })
        .then((result) => setPreview(result))
        .catch(() => setPreview(null));
    }, 250);
    return () => window.clearTimeout(timer);
  }, [text, base]);

  const dirty = Boolean(base) && text !== base?.text;
  const canSave = dirty && Boolean(preview?.valid);

  const save = async () => {
    if (!base || !preview?.valid) return;
    if (preview.rename && !window.confirm(`Renaming to "${preview.name}" moves the saved baseline. Continue?`)) {
      return;
    }
    setBusy("save");
    onError(null);
    onMessage(null);
    try {
      const saved = await invoke<Save>("scenario.save", {
        name: base.path,
        text,
        baseHash: base.revision,
      });
      const source = await invoke<Source>("scenario.source", { name: saved.path });
      setBase(source);
      setText(source.text);
      onMessage(`Saved ${saved.path}: ${saved.steps} step(s)${saved.backup ? " · backup created" : ""}`);
      await onSaved(saved.path);
    } catch (caught) {
      onError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const create = async () => {
    const name = newName.trim();
    if (!name) {
      onError("Type a name for the new scenario first.");
      return;
    }
    setBusy("create");
    onError(null);
    onMessage(null);
    try {
      const saved = await invoke<Save>("scenario.create", { name });
      setNewName("");
      onMessage(`Created ${saved.path}`);
      await onSaved(saved.path);
    } catch (caught) {
      onError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const kinds = preview && Object.entries(preview.kinds);
  const edited = preview ? preview.changes.filter(Boolean).length : 0;

  return (
    <div className="scenario-editor">
      <div className="sdk-row">
        <input
          value={newName}
          onChange={(event) => setNewName(event.target.value)}
          placeholder="New scenario name"
          spellCheck={false}
        />
        <button className="button" onClick={() => void create()} disabled={Boolean(busy)}>
          {busy === "create" ? "Creating…" : "New scenario"}
        </button>
      </div>
      {base ? (
        <>
          <div className="editor-head">
            <div>
              <strong className="mono">{base.path}</strong>
              <p className="muted small-note">
                {preview?.valid
                  ? `${preview.steps} step(s)` + (kinds && kinds.length ? ` · ${kinds.map(([kind, count]) => `${kind} ${count}`).join(" · ")}` : "")
                  : "Waiting for valid JSON…"}
                {dirty ? ` · ${edited} step(s) changed` : " · unchanged"}
              </p>
            </div>
            <div className="actions">
              <button className="button" onClick={() => setText(base.text)} disabled={!dirty || Boolean(busy)}>
                Revert
              </button>
              <button
                className="button primary"
                onClick={() => void save()}
                disabled={!canSave || Boolean(busy)}
                title="Validate, back up, and write the scenario"
              >
                {busy === "save" ? "Saving…" : "Save scenario"}
              </button>
            </div>
          </div>
          <textarea
            className="scenario-text mono"
            aria-label="Scenario JSON"
            value={text}
            spellCheck={false}
            onChange={(event) => setText(event.target.value)}
          />
          {preview && !preview.valid && (
            <p className="alert error">{preview.error}</p>
          )}
          {preview?.valid && preview.rename && (
            <p className="preview-warning">
              Renaming to “{preview.name}” moves {preview.rename}'s saved baseline with it.
            </p>
          )}

        </>
      ) : (
        <p className="muted small-note">
          Select a scenario above to edit its JSON, or create a starter scenario.
        </p>
      )}
    </div>
  );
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
  const [selectedPath, setSelectedPath] = useState<string>("");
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
      setSelectedPath(
        (current) =>
          (result.scenarios.find((item) => item.path === current) || result.scenarios[0])?.path || ""
      );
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

  const chosen = scenarios.find((item) => item.path === selectedPath) || null;
  const selected = chosen?.name || "";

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
              className={"catalog-chip " + (item.path === selectedPath ? "active" : "")}
              key={item.path}
              title={item.valid ? item.path : item.error || item.path}
              onClick={() => {
                setSelectedPath(item.path);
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
      {!canUseSdk && <p className="muted small-note">Set a Ren'Py SDK path above to run scenarios.</p>}
      <Editor
        selected={selected}
        scenarios={scenarios}
        onError={setError}
        onMessage={setMessage}
        onSaved={async (savedPath) => {
          await load();
          setSelectedPath(savedPath);
        }}
      />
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
