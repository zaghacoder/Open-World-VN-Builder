import { useEffect, useMemo, useRef, useState } from "react";
import { invoke, reveal } from "../api";
import type { ProjectSnapshot } from "../types";
import BackupPanel from "./BackupPanel";
import LocalizationPanel from "./LocalizationPanel";
import ScenarioPanel from "./ScenarioPanel";

type LogEntry = { at: string; kind: "info" | "ok" | "error"; text: string };

function diagnosticsText(value: any): string {
  if (!Array.isArray(value?.diagnostics) || !value.diagnostics.length) return "";
  return value.diagnostics
    .map((item: any) => {
      const location = [item.path, item.line].filter((part) => part !== null && part !== undefined && part !== "").join(":");
      return `${String(item.severity || "error").toUpperCase()}${location ? " " + location : ""}: ${item.message}`;
    })
    .join("\n");
}

function summarise(value: any): string {
  if (!value) return "";
  if (value.tests) {
    return value.tests
      .map((test: any) => {
        const details = diagnosticsText(test);
        return test.suite + ": " + (test.ok ? "PASS" : "FAIL") + (details ? "\n" + details : "");
      })
      .join("\n");
  }
  if (value.diagnostics?.length) return diagnosticsText(value);
  if (value.lineCount !== undefined) {
    return "Exported " + value.lineCount + " lines\nCSV " + value.csv + "\nJSON " + value.json;
  }
  if (value.counts && value.issues) {
    return (
      "Audit: " +
      (value.ok ? "OK" : "FAIL") +
      "\n" +
      value.counts.errors +
      " error(s), " +
      value.counts.warnings +
      " warning(s)\n" +
      value.assets.referenced +
      "/" +
      value.assets.registered +
      " assets referenced"
    );
  }
  if (value.contentHash) {
    return "Built " + value.files + " files\nContent hash " + value.contentHash + "\nOutput " + value.output;
  }
  if (value.version) return "Ren'Py " + value.version + "\n" + value.root;
  return JSON.stringify(value, null, 2);
}

export default function BuildView({
  snapshot,
  sdkPath,
  setSdkPath,
  onSnapshot,
}: {
  snapshot: ProjectSnapshot;
  sdkPath: string;
  setSdkPath: (value: string) => void;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [force, setForce] = useState(false);
  const [sdkStatus, setSdkStatus] = useState<string>("");
  const [lastBuild, setLastBuild] = useState<string>("");
  const [audit, setAudit] = useState<any>(null);
  const trustedProject = useRef<string | null>(null);
  const customCode = snapshot.summary.customCode || [];

  useEffect(() => {
    setAudit(null);
  }, [snapshot.root]);

  const errors = snapshot.issues.filter((issue) => issue.severity === "error");
  const append = (kind: LogEntry["kind"], text: string) =>
    setLog((current) => [{ at: new Date().toLocaleTimeString(), kind, text }, ...current].slice(0, 60));

  const confirmCustomCode = (action: string, files = customCode): boolean => {
    if (!files.length || trustedProject.current === snapshot.root) return true;
    const listed = files.slice(0, 6).join("\n");
    const more = files.length > 6 ? `\n…and ${files.length - 6} more` : "";
    const accepted = window.confirm(
      `This project contains ${files.length} custom Python/Ren'Py file(s):\n\n` +
        listed +
        more +
        `\n\n${action} compiles and runs this code with your user account. ` +
        "Only continue if you trust this project."
    );
    if (accepted) trustedProject.current = snapshot.root;
    return accepted;
  };

  const run = async (label: string, method: string, params: Record<string, unknown> = {}) => {
    if (["project.lint", "project.test", "project.launch"].includes(method)) {
      let files = customCode;
      try {
        const latest = await invoke<ProjectSnapshot>("project.snapshot");
        files = latest.summary.customCode || [];
        onSnapshot(latest);
      } catch {
        // Fall back to the last known snapshot; the core still enforces trust.
      }
      if (!confirmCustomCode(label, files)) {
        append("error", label + " cancelled: custom code was not trusted");
        return null;
      }
      if (files.length) params = { ...params, acknowledgeCustomCode: true };
    }
    setBusy(label);
    append("info", label + " started");
    try {
      const result = await invoke<any>(method, params);
      append("ok", label + " complete\n" + summarise(result));
      if (result?.contentHash && result?.output) setLastBuild(result.output);
      if (method === "project.compile" || method === "project.lint" || method === "project.test") {
        try {
          const fresh = await invoke<ProjectSnapshot>("project.snapshot");
          onSnapshot(fresh);
        } catch {
          // The build result is still useful if the snapshot fails.
        }
      }
      return result;
    } catch (caught) {
      append("error", label + " failed\n" + (caught as Error).message);
      return null;
    } finally {
      setBusy(null);
    }
  };

  const detect = async () => {
    setBusy("detect");
    setSdkStatus("");
    try {
      const info = await invoke<any>("sdk.detect", { path: sdkPath });
      setSdkStatus("Ren'Py " + info.version + " · " + info.root);
      append("ok", "SDK detected\n" + info.version + "\n" + info.root);
    } catch (caught) {
      setSdkStatus("SDK not found");
      append("error", (caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const auditProject = async () => {
    const result = await run("Audit", "project.audit");
    if (result) setAudit(result);
  };

  const canUseSdk = Boolean(sdkPath.trim());
  const stage = useMemo(() => {
    if (!snapshot.entities.dialogues?.length) return "No dialogue";
    if (errors.length) return "Fix validation errors first";
    return "Ready to build";
  }, [snapshot, errors.length]);

  return (
    <div className="build-view">
      <div className="page-head">
        <div>
          <span className="eyebrow">Build &amp; verify</span>
          <h1>From authored content to Ren'Py</h1>
          <p className="muted">Compilation never needs the SDK. Lint, test and launch use the external Ren'Py 8.5.3 SDK.</p>
        </div>
        <div className="status-cluster">
          <div className={"status-dot " + (errors.length ? "bad" : "good")} />
          <div>
            <strong>{stage}</strong>
            <span className="muted">{snapshot.issues.length} diagnostics</span>
          </div>
        </div>
      </div>

      <div className="build-grid">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Ren'Py SDK</h2>
              <span className="muted">Version 8.5.3 exactly; the SDK is never embedded</span>
            </div>
            <span className={"pill " + (canUseSdk ? "good" : "")}>{canUseSdk ? "path set" : "not set"}</span>
          </div>
          <div className="sdk-row">
            <input
              value={sdkPath}
              onChange={(event) => setSdkPath(event.target.value)}
              placeholder="D:\\Ren'Py\\renpy-8.5.3-sdk"
              spellCheck={false}
            />
            <button className="button" onClick={detect} disabled={Boolean(busy) || !canUseSdk}>
              {busy === "detect" ? "Checking…" : "Detect"}
            </button>
          </div>
          {sdkStatus && <p className="muted mono">{sdkStatus}</p>}
          <p className="muted small-note">The path is stored locally in this studio, not in the project.</p>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Build controls</h2>
              <span className="muted">Generated output is replaceable and hash-checked</span>
            </div>
          </div>
          <label className="check-row">
            <input type="checkbox" checked={force} onChange={(event) => setForce(event.target.checked)} />
            <span>Force rebuild if generated files were hand-edited</span>
          </label>
          {customCode.length > 0 && (
            <div className="alert warning">
              <strong>Custom executable code</strong>
              <p>
                This project includes {customCode.length} file(s) under <code>custom/</code> that Ren'Py can
                execute. Lint, tests, and Launch ask for confirmation; review the code before trusting it.
              </p>
              <p className="mono small-note">{customCode.slice(0, 4).join(" · ")}</p>
            </div>
          )}
          <div className="button-row">
            <button className="button primary" disabled={Boolean(busy) || errors.length > 0} onClick={() => run("Compile", "project.compile", { includeTests: true, force })}>
              {busy === "Compile" ? "Compiling…" : "Compile"}
            </button>
            <button className="button" disabled={Boolean(busy) || !canUseSdk || errors.length > 0} onClick={() => run("Lint", "project.lint", { sdk: sdkPath, force })}>
              {busy === "Lint" ? "Linting…" : "Lint"}
            </button>
            <button className="button" disabled={Boolean(busy) || !canUseSdk || errors.length > 0} onClick={() => run("Test", "project.test", { sdk: sdkPath, force })}>
              {busy === "Test" ? "Testing…" : "Run all tests"}
            </button>
            <button className="button" disabled={Boolean(busy)} onClick={() => void auditProject()}>
              {busy === "Audit" ? "Auditing…" : "Audit project"}
            </button>
            <button className="button accent" disabled={Boolean(busy) || !canUseSdk || errors.length > 0} onClick={() => run("Launch", "project.launch", { sdk: sdkPath, force })}>
              Launch game
            </button>
          </div>
          {lastBuild && (
            <button className="link-button" onClick={() => reveal(lastBuild)}>Open build folder</button>
          )}
          {errors.length > 0 && <p className="alert error">Resolve the {errors.length} validation errors before compiling, linting or testing.</p>}
          {audit && (
            <div className="audit-box">
              <div className="audit-head">
                <strong className={audit.ok ? "good-text" : "bad-text"}>
                  Audit {audit.ok ? "OK" : "failed"}
                </strong>
                <span className="muted">
                  {audit.counts.errors} error(s) · {audit.counts.warnings} warning(s) ·{" "}
                  {audit.assets.referenced}/{audit.assets.registered} assets referenced
                </span>
              </div>
              {audit.issues.length === 0 ? (
                <span className="muted">No warnings. Every registered asset is referenced.</span>
              ) : (
                audit.issues.map((issue: any, index: number) => (
                  <div className="audit-issue" key={index}>
                    <b>{issue.code}</b> {issue.message}
                    {issue.path && <span className="mono"> {issue.path}</span>}
                  </div>
                ))
              )}
            </div>
          )}
        </section>

        <LocalizationPanel snapshot={snapshot} onSnapshot={onSnapshot} />

        <ScenarioPanel
          snapshot={snapshot}
          sdkPath={sdkPath}
          canUseSdk={canUseSdk}
          customCode={customCode}
          confirmCustomCode={confirmCustomCode}
        />

        <BackupPanel snapshot={snapshot} onSnapshot={onSnapshot} />

        <section className="panel log-panel span-2">
          <div className="panel-head">
            <div>
              <h2>Output</h2>
              <span className="muted">Newest first</span>
            </div>
            <button className="button small" onClick={() => setLog([])}>Clear</button>
          </div>
          {!log.length ? (
            <p className="muted">Compile the project to generate a Ren'Py build. Lint and tests run against that build.</p>
          ) : (
            <div className="log">
              {log.map((entry, index) => (
                <div key={index} className={"log-entry " + entry.kind}>
                  <span className="log-time">{entry.at}</span>
                  <pre>{entry.text}</pre>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
