import { useEffect, useMemo, useState } from "react";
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

type FormField = { name: string; type: string; required: boolean; values?: string[] };
type Form = Record<string, FormField[]>;
type Step = { type: string; label?: string; [key: string]: unknown };

type StepsView = {
  path: string;
  name: string;
  description: string;
  revision: string;
  steps: Step[];
  kinds: Record<string, number>;
  form: Form;
};

type Edit = {
  index: number;
  kind: string;
  label: string;
  change: "added" | "removed" | "edited";
  fields: { field: string; before: unknown; after: unknown }[];
};

type Preview = {
  valid: boolean;
  error: string | null;
  steps: number;
  kinds: Record<string, number>;
  baseline: string | null;
  changed: boolean;
  changes: boolean[];
  edits: Edit[];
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

const COMPARISONS = ["equals", "notEquals", "contains"];

function comparisonOf(step: Step): string | null {
  return COMPARISONS.find((key) => key in step) || null;
}

function showValue(value: unknown): string {
  if (value === undefined) return "";
  return typeof value === "string" ? value : JSON.stringify(value);
}

function readValue(raw: string): unknown {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  try {
    return JSON.parse(trimmed);
  } catch {
    return raw;
  }
}

function emptyStep(kind: string): Step {
  const step: Step = { type: kind };
  if (kind === "checkpoint") return step;
  step.label = "";
  if (kind === "action") step.id = "rest";
  if (kind === "travel") step.destination = "harbor";
  if (kind === "advance") step.minutes = 30;
  if (kind === "assert") {
    step.path = "day";
    step.equals = 1;
    return step;
  }
  step.expect = true;
  return step;
}

function retypeStep(step: Step, kind: string): Step {
  const next = emptyStep(kind);
  if (step.label !== undefined) next.label = step.label;
  return next;
}

function StepFields({
  step,
  form,
  onChange,
}: {
  step: Step;
  form: FormField[];
  onChange: (next: Step) => void;
}) {
  if (!form.length) {
    return <span className="step-none">no fields</span>;
  }
  const set = (field: FormField, value: unknown) => {
    const next: Step = { ...step };
    if (field.name === "comparison") {
      const previous = comparisonOf(step) || "equals";
      const current = String(value);
      const carried = next[previous];
      delete next[previous];
      next[current] = carried === undefined ? "" : carried;
    } else if (field.name === "value") {
      next[comparisonOf(step) || "equals"] = value;
    } else if (field.type === "boolean") {
      next[field.name] = value === true;
    } else if (field.type === "integer") {
      const parsed = Number.parseInt(String(value), 10);
      next[field.name] = Number.isFinite(parsed) ? parsed : 0;
    } else {
      next[field.name] = value;
    }
    onChange(next);
  };
  return (
    <>
      {form.map((field) => {
        if (field.name === "comparison") {
          return (
            <select
              key={field.name}
              className="step-field step-width-xs"
              value={comparisonOf(step) || "equals"}
              onChange={(event) => set(field, event.target.value)}
            >
              {(field.values || COMPARISONS).map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          );
        }
        if (field.type === "boolean") {
          return (
            <select
              key={field.name}
              className="step-field step-width-xs"
              value={step[field.name] === false ? "false" : "true"}
              onChange={(event) => set(field, event.target.value === "true")}
            >
              <option value="true">expect ok</option>
              <option value="false">expect fail</option>
            </select>
          );
        }
        const value =
          field.name === "value"
            ? step[comparisonOf(step) || "equals"]
            : step[field.name];
        return (
          <input
            key={field.name}
            className={
              "step-field mono " +
              (field.name === "path"
                ? "step-width-lg"
                : field.type === "json"
                  ? "step-width-sm"
                  : "")
            }
            value={showValue(value)}
            placeholder={field.name}
            spellCheck={false}
            onChange={(event) =>
              set(field, field.type === "json" ? readValue(event.target.value) : event.target.value)
            }
          />
        );
      })}
    </>
  );
}

function StepList({
  steps,
  form,
  edits,
  onChange,
}: {
  steps: Step[];
  form: Form;
  edits: Edit[];
  onChange: (next: Step[]) => void;
}) {
  const changed = new Set(edits.filter((edit) => edit.change !== "removed").map((edit) => edit.index));
  const kinds = Object.keys(form);
  const move = (index: number, offset: number) => {
    const target = index + offset;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    const [item] = next.splice(index, 1);
    next.splice(target, 0, item);
    onChange(next);
  };
  const replace = (index: number, step: Step) => {
    const next = [...steps];
    next[index] = step;
    onChange(next);
  };
  return (
    <div className="step-list">
      {steps.map((step, index) => (
        <div className={"step-row" + (changed.has(index) ? " changed" : "")} key={index}>
          <span className="step-index">{index + 1}</span>
          <select
            className="step-kind"
            value={step.type}
            aria-label={`Step ${index + 1} kind`}
            onChange={(event) => replace(index, retypeStep(step, event.target.value))}
          >
            {kinds.map((kind) => (
              <option key={kind} value={kind}>
                {kind}
              </option>
            ))}
          </select>
          <input
            className="step-field step-width-md"
            value={typeof step.label === "string" ? step.label : ""}
            placeholder="label"
            spellCheck={false}
            aria-label={`Step ${index + 1} label`}
            onChange={(event) => replace(index, { ...step, label: event.target.value })}
          />
          <StepFields
            step={step}
            form={form[step.type] || []}
            onChange={(next) => replace(index, next)}
          />
          <span className="step-actions">
            <button
              className="icon-button"
              title="Move up"
              disabled={index === 0}
              onClick={() => move(index, -1)}
            >
              ↑
            </button>
            <button
              className="icon-button"
              title="Move down"
              disabled={index === steps.length - 1}
              onClick={() => move(index, 1)}
            >
              ↓
            </button>
            <button
              className="icon-button"
              title="Duplicate"
              onClick={() => {
                const copy: Step = { ...step };
                if (typeof copy.label === "string") {
                  copy.label = `${copy.label || step.type} copy`;
                }
                const next = [...steps];
                next.splice(index + 1, 0, copy);
                onChange(next);
              }}
            >
              ❐
            </button>
            <button
              className="icon-button danger-text"
              title="Delete"
              onClick={() => onChange(steps.filter((_, at) => at !== index))}
            >
              ✕
            </button>
          </span>
        </div>
      ))}
      <div className="step-add">
        {kinds.map((kind) => (
          <button
            key={kind}
            className="catalog-chip"
            onClick={() => onChange([...steps, emptyStep(kind)])}
          >
            + {kind}
          </button>
        ))}
      </div>
    </div>
  );
}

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
  const [form, setForm] = useState<Form>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mode, setMode] = useState<"steps" | "json">("steps");
  const [busy, setBusy] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const chosen = scenarios.find((item) => item.path === selected) || null;

  useEffect(() => {
    let live = true;
    setPreview(null);
    if (!chosen) {
      setBase(null);
      setForm({});
      setText("");
      return;
    }
    void (async () => {
      try {
        const [source, view] = await Promise.all([
          invoke<Source>("scenario.source", { name: chosen.path }),
          invoke<StepsView>("scenario.steps", { name: chosen.path }),
        ]);
        if (!live) return;
        setBase(source);
        setForm(view.form);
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

  const document = useMemo(() => {
    try {
      const parsed = JSON.parse(text);
      return parsed && typeof parsed === "object" ? (parsed as { steps?: Step[] }) : null;
    } catch {
      return null;
    }
  }, [text]);
  const steps = Array.isArray(document?.steps) ? (document?.steps as Step[]) : null;

  const commit = (next: Step[]) => {
    if (!document) return;
    setText(JSON.stringify({ ...document, steps: next }, null, 2));
  };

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
                  ? `${preview.steps} step(s)` +
                    (kinds && kinds.length
                      ? ` · ${kinds.map(([kind, count]) => `${kind} ${count}`).join(" · ")}`
                      : "")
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
          <div className="scenario-modes">
            <button
              className={"catalog-chip " + (mode === "steps" ? "active" : "")}
              onClick={() => setMode("steps")}
            >
              Steps
            </button>
            <button
              className={"catalog-chip " + (mode === "json" ? "active" : "")}
              onClick={() => setMode("json")}
            >
              JSON
            </button>
            {!steps && <span className="muted small-note">Fix the JSON below to use the step editor.</span>}
          </div>
          {mode === "steps" && steps ? (
            <StepList
              steps={steps}
              form={form}
              edits={preview?.edits || []}
              onChange={commit}
            />
          ) : (
            <textarea
              className="scenario-text mono"
              aria-label="Scenario JSON"
              value={text}
              spellCheck={false}
              onChange={(event) => setText(event.target.value)}
            />
          )}
          {preview && !preview.valid && <p className="alert error">{preview.error}</p>}
          {preview?.valid && preview.rename && (
            <p className="preview-warning">
              Renaming to “{preview.name}” moves {preview.rename}'s saved baseline with it.
            </p>
          )}
          {preview?.valid && preview.edits.length > 0 && (
            <div className="scenario-edits">
              {preview.edits.slice(0, 8).map((edit, at) => (
                <p className="backup-change" key={`edit-${at}`}>
                  <b>{edit.change}</b>
                  <span>
                    step {edit.index + 1} ({edit.kind})
                    {edit.fields.length
                      ? ": " +
                        edit.fields
                          .slice(0, 4)
                          .map(
                            (field) =>
                              `${field.field} ${showValue(field.before) || "—"} → ${showValue(field.after) || "—"}`,
                          )
                          .join(", ")
                      : ""}
                  </span>
                </p>
              ))}
              {preview.edits.length > 8 && (
                <p className="muted small-note">{preview.edits.length - 8} more change(s)</p>
              )}
            </div>
          )}
        </>
      ) : (
        <p className="muted small-note">
          Select a scenario above to edit its steps, or create a starter scenario.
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
        selected={selectedPath}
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