import { useEffect, useMemo, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { invoke } from "../api";
import type { ProjectSnapshot } from "../types";
import { useDirtyGuard } from "../unsaved";

type FileInfo = {
  path: string;
  size: number;
  kind: "build" | "content" | "custom";
  owner: "generated" | "authored" | "custom";
  editable: boolean;
};

type LintDiagnostic = {
  severity?: string;
  code?: string;
  message: string;
  path?: string;
  line?: number | null;
};

type CheckResult = {
  ok: boolean;
  diagnostics: LintDiagnostic[];
};

function formatBytes(value: number): string {
  if (value < 1024) return value + " B";
  if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KB";
  return (value / (1024 * 1024)).toFixed(1) + " MB";
}

function diagnosticLocation(item: LintDiagnostic): string {
  return [item.path, item.line].filter((part) => part !== null && part !== undefined && part !== "").join(":");
}

export default function AdvancedView({
  snapshot,
  sdkPath,
  onSnapshot,
}: {
  snapshot: ProjectSnapshot;
  sdkPath: string;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
}) {
  const [files, setFiles] = useState<FileInfo[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [filter, setFilter] = useState("");
  const [kind, setKind] = useState("all");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);
  const [showNew, setShowNew] = useState(false);
  const [newPath, setNewPath] = useState("");
  const gutterRef = useRef<HTMLDivElement>(null);

  const selectedInfo = files.find((file) => file.path === selected) || null;
  const editable = Boolean(selectedInfo?.editable);
  useDirtyGuard("advanced-editor", dirty);

  const openFile = async (path: string, force = false) => {
    if (!force && dirty && !window.confirm("Discard unsaved changes?")) return;
    setError(null);
    setNotice(null);
    try {
      const result = await invoke<{ path: string; text: string }>("advanced.read", { path });
      setSelected(result.path);
      setText(result.text);
      setDirty(false);
      setCheck(null);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const loadFiles = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await invoke<{ files: FileInfo[] }>("advanced.files");
      setFiles(result.files);
      if (!selected && result.files.length) {
        const preferred =
          result.files.find((file) => file.path.endsWith("game/script.rpy")) ||
          result.files.find((file) => file.path === "custom/README.md") ||
          result.files.find((file) => file.editable) ||
          result.files[0];
        await openFile(preferred.path, true);
      } else if (selected && !result.files.some((file) => file.path === selected)) {
        setSelected(null);
        setText("");
        setDirty(false);
      }
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadFiles();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot.root, snapshot.project.contentVersion]);

  const saveFile = async (): Promise<boolean> => {
    if (!selected || !editable) return false;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const result = await invoke<{ path: string; size: number }>("advanced.write", {
        path: selected,
        text,
      });
      setSelected(result.path);
      setDirty(false);
      setCheck(null);
      setFiles((current) =>
        current.map((file) => (file.path === result.path ? { ...file, size: result.size } : file))
      );
      setNotice("Saved " + result.path);
      await refreshSnapshot();
      return true;
    } catch (caught) {
      setError((caught as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  };

  const createFile = async () => {
    if (dirty && !window.confirm("Discard unsaved changes?")) return;
    let path = newPath.trim().replace(/\\/g, "/").replace(/^\.?\//, "");
    if (!path) {
      setError("Enter a path for the new custom file.");
      return;
    }
    path = /^custom\//i.test(path) ? "custom/" + path.slice(7) : "custom/" + path;
    if (!/\.(rpy|py|json|md|txt)$/i.test(path)) {
      setError("Custom files must end in .rpy, .py, .json, .md, or .txt.");
      return;
    }
    if (files.some((file) => file.path.toLowerCase() === path.toLowerCase())) {
      setError("That file already exists. Select it in the list to edit it.");
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const result = await invoke<{ path: string }>("advanced.write", { path, text: "" });
      const listing = await invoke<{ files: FileInfo[] }>("advanced.files");
      setFiles(listing.files);
      setShowNew(false);
      setNewPath("");
      await openFile(result.path, true);
      await refreshSnapshot();
      setNotice("Created " + result.path);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const deleteFile = async () => {
    if (!selected || !editable) return;
    if (!window.confirm("Delete " + selected + "? A backup is kept in .owvn/backups.")) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await invoke("advanced.delete", { path: selected });
      const remaining = files.filter((file) => file.path !== selected);
      setFiles(remaining);
      setSelected(null);
      setText("");
      setDirty(false);
      setCheck(null);
      if (remaining.length) await openFile(remaining[0].path, true);
      await refreshSnapshot();
      setNotice("Deleted " + selected);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const refreshSnapshot = async () => {
    try {
      onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
    } catch {
      // The file operation already succeeded; a later refresh can retry.
    }
  };

  const checkProject = async () => {
    if (dirty && !(await saveFile())) return;
    const latest = await invoke<ProjectSnapshot>("project.snapshot");
    const customCode = latest.summary.customCode || [];
    if (
      customCode.length &&
      !window.confirm(
        `This project contains ${customCode.length} custom Python/Ren'Py file(s). ` +
          "Ren'Py check compiles and runs this code with your user account. Continue only if you trust it."
      )
    ) {
      setError("Ren'Py check cancelled: custom code was not trusted.");
      return;
    }
    setChecking(true);
    setCheck(null);
    setError(null);
    setNotice(null);
    try {
      const result = await invoke<{ ok?: boolean; diagnostics?: LintDiagnostic[] }>("project.lint", {
        sdk: sdkPath || "",
        acknowledgeCustomCode: customCode.length > 0 ? true : undefined,
      });
      const diagnostics = Array.isArray(result.diagnostics) ? result.diagnostics : [];
      setCheck({ ok: result.ok !== false && diagnostics.length === 0, diagnostics });
      try {
        onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
      } catch {
        // Lint results are still useful if the snapshot refresh fails.
      }
      await loadFiles();
      setNotice(
        result.ok === false || diagnostics.length
          ? "Ren'Py check found problems."
          : "Ren'Py check passed."
      );
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setChecking(false);
    }
  };

  const onEditorChange = (event: ChangeEvent<HTMLTextAreaElement>) => {
    setText(event.target.value);
    setDirty(true);
    setNotice(null);
  };

  const onEditorKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      void saveFile();
      return;
    }
    if (event.key === "Tab") {
      event.preventDefault();
      const target = event.currentTarget;
      const start = target.selectionStart;
      const end = target.selectionEnd;
      const next = text.slice(0, start) + "    " + text.slice(end);
      setText(next);
      setDirty(true);
      window.requestAnimationFrame(() => {
        target.selectionStart = target.selectionEnd = start + 4;
      });
    }
  };

  const visible = useMemo(
    () =>
      files.filter((file) => {
        if (kind !== "all" && file.kind !== kind) return false;
        return file.path.toLowerCase().includes(filter.toLowerCase());
      }),
    [files, filter, kind]
  );

  const lineCount = useMemo(() => text.split(/\r\n|\r|\n/).length, [text]);
  const editorBytes = useMemo(() => new TextEncoder().encode(text).length, [text]);

  return (
    <div className="advanced-view">
      <div className="page-head">
        <div>
          <span className="eyebrow">Advanced mode</span>
          <h1>Author, inspect, check</h1>
          <p className="muted">
            Edit hand-authored Ren'Py and Python under <span className="mono">custom/</span>. Generated
            build output and structured content stay read-only here.
          </p>
        </div>
        <div className="button-row">
          <button className="button" onClick={() => setShowNew((value) => !value)} disabled={saving}>
            New custom file
          </button>
          <button className="button" onClick={loadFiles} disabled={loading || saving}>
            {loading ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert ok">{notice}</div>}
      <div className="advanced-layout">
        <section className="file-panel">
          <div className="file-filters">
            <input
              placeholder="Filter files"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
            <select value={kind} onChange={(event) => setKind(event.target.value)}>
              <option value="all">all</option>
              <option value="build">build</option>
              <option value="content">content</option>
              <option value="custom">custom</option>
            </select>
          </div>
          <div className="file-list">
            {visible.map((file) => (
              <button
                key={file.path}
                className={"file-item" + (selected === file.path ? " active" : "")}
                onClick={() => void openFile(file.path)}
                title={file.path}
              >
                <span className="file-path">{file.path}</span>
                <span className="file-meta">
                  <span className={"owner-tag " + file.owner}>{file.owner}</span>
                  <span className="file-size">{formatBytes(file.size)}</span>
                </span>
              </button>
            ))}
            {!visible.length && <p className="empty">No files match.</p>}
          </div>
        </section>
        <section className="code-panel">
          <div className="code-head">
            <div className="code-title">
              <span className="mono">{selected || "Select a file"}</span>
              {selectedInfo && (
                <span className={"pill" + (editable ? " good" : "")}>
                  {editable ? "author-owned · editable" : selectedInfo.owner + " · read-only"}
                </span>
              )}
            </div>
            <div className="code-actions">
              {editable && (
                <>
                  <button className="button small" onClick={() => void saveFile()} disabled={!dirty || saving}>
                    {saving ? "Saving…" : "Save"}
                  </button>
                  <button className="button small" onClick={() => void openFile(selected!, true)} disabled={saving}>
                    Reload
                  </button>
                  <button className="button small danger" onClick={() => void deleteFile()} disabled={saving}>
                    Delete
                  </button>
                </>
              )}
              <button
                className="button small"
                onClick={() => void checkProject()}
                disabled={checking || saving}
                title="Save the current file, compile, and run Ren'Py lint with the configured SDK."
              >
                {checking ? "Checking…" : "Check with Ren'Py"}
              </button>
            </div>
          </div>
          {showNew && (
            <div className="new-file-row">
              <input
                autoFocus
                value={newPath}
                placeholder="custom/extra.rpy"
                onChange={(event) => setNewPath(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void createFile();
                  if (event.key === "Escape") setShowNew(false);
                }}
              />
              <button className="button small primary" onClick={() => void createFile()} disabled={saving}>
                Create
              </button>
              <button className="button small ghost" onClick={() => setShowNew(false)}>
                Cancel
              </button>
            </div>
          )}
          {editable ? (
            <div className="editor-stack">
              <div className="line-gutter" ref={gutterRef} aria-hidden="true">
                {Array.from({ length: lineCount }, (_, index) => (
                  <span key={index}>{index + 1}</span>
                ))}
              </div>
              <textarea
                className="code-editor"
                value={text}
                onChange={onEditorChange}
                onKeyDown={onEditorKeyDown}
                onScroll={(event) => {
                  if (gutterRef.current) gutterRef.current.scrollTop = event.currentTarget.scrollTop;
                }}
                spellCheck={false}
                wrap="off"
                aria-label={"Editing " + (selected || "custom file")}
              />
            </div>
          ) : (
            <pre className="code-view">{text || "// No file selected"}</pre>
          )}
          <div className="code-foot">
            <span>
              {lineCount} lines · {formatBytes(editorBytes)}
              {dirty ? " · unsaved changes" : ""}
            </span>
            <span className="mono">
              {editable ? "Ctrl+S saves · changes are backed up" : "select a custom file to edit"}
            </span>
          </div>
          {check && (
            <div className={"code-diagnostics " + (check.ok ? "ok" : "bad")}>
              <div className="diag-head">
                <strong>Ren'Py check</strong>
                <span>
                  {check.ok
                    ? "passed"
                    : check.diagnostics.length + " diagnostic" + (check.diagnostics.length === 1 ? "" : "s")}
                </span>
              </div>
              {check.diagnostics.length ? (
                <ul>
                  {check.diagnostics.map((item, index) => (
                    <li key={index}>
                      <span className={"diag-severity " + (item.severity || "error")}>
                        {(item.severity || "error").toUpperCase()}
                      </span>{" "}
                      <span className="mono">{diagnosticLocation(item)}</span> {item.message}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No lint problems reported by the configured Ren'Py SDK.</p>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
