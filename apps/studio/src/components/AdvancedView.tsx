import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "../api";
import type {
  CodeChangeApply,
  CodeChangePreview,
  CodeChangeSetDetail,
  CodeChangeSetInfo,
  CodeDiagnostic,
  CodeDiagnosticsResult,
  CodeFile,
  CodeFileInfo,
  CodeLocation,
  CodeRelationship,
  CodeSearchResult,
  ProjectSnapshot,
} from "../types";
import { useDirtyGuard } from "../unsaved";
import CodeEditor, { type EditorDocument, type RevealTarget } from "./CodeEditor";
import { DEFAULT_SHORTCUTS, parseShortcut, shortcutMatches } from "../shortcuts";

type Tab = {
  path: string;
  text: string;
  savedText: string;
  revision: string;
  language: string;
  owner: "generated" | "authored" | "custom";
  editable: boolean;
  size: number;
};

type LintDiagnostic = {
  severity?: string;
  code?: string;
  message: string;
  path?: string;
  line?: number | null;
};

type LintResult = { ok: boolean; diagnostics: LintDiagnostic[] };
type SideTab = "files" | "search" | "changes" | "history";

const RECENT_KEY = "owvn.recentCode";
const ACTIVE_KEY = "owvn.activeCodePath";
const SETTINGS_KEY = "owvn.editorSettings";
const OWNER_LABELS = { generated: "generated", authored: "authored", custom: "custom" } as const;

function formatBytes(value: number): string {
  if (value < 1024) return value + " B";
  if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KB";
  return (value / (1024 * 1024)).toFixed(1) + " MB";
}

function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? ({ ...fallback, ...JSON.parse(raw) } as T) : fallback;
  } catch {
    return fallback;
  }
}

function readRecent(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_KEY);
    const items = raw ? JSON.parse(raw) : [];
    return Array.isArray(items) ? items.filter((item) => typeof item === "string") : [];
  } catch {
    return [];
  }
}

function toDiagnostic(item: LintDiagnostic): CodeDiagnostic {
  return {
    severity: item.severity === "warning" ? "warning" : item.severity === "info" ? "info" : "error",
    code: item.code || "renpy-lint",
    message: item.message,
    path: item.path || "",
    line: item.line || 1,
    column: 1,
    endColumn: 2,
    source: "renpy-lint",
  };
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
  const [files, setFiles] = useState<CodeFileInfo[]>([]);
  const [tabs, setTabs] = useState<Tab[]>([]);
  const [activePath, setActivePath] = useState<string | null>(null);
  const [sideTab, setSideTab] = useState<SideTab>("files");
  const [filter, setFilter] = useState("");
  const [kind, setKind] = useState("all");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [activeDiagnostics, setActiveDiagnostics] = useState<CodeDiagnostic[]>([]);
  const [projectDiagnostics, setProjectDiagnostics] = useState<CodeDiagnosticsResult | null>(null);
  const [lint, setLint] = useState<LintResult | null>(null);
  const [reveal, setReveal] = useState<RevealTarget | null>(null);
  const [cursor, setCursor] = useState({ line: 1, column: 1, selected: 0 });
  const [recent, setRecent] = useState<string[]>(readRecent);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResult, setSearchResult] = useState<CodeSearchResult | null>(null);
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchOptions, setSearchOptions] = useState({ caseSensitive: false, wholeWord: false, regex: false });
  const [searchOwners, setSearchOwners] = useState<string[]>([]);
  const [preview, setPreview] = useState<CodeChangePreview | null>(null);
  const [history, setHistory] = useState<CodeChangeSetInfo[]>([]);
  const [historyDetail, setHistoryDetail] = useState<CodeChangeSetDetail | null>(null);
  const [historyFiles, setHistoryFiles] = useState<string[]>([]);
  const [undoPreview, setUndoPreview] = useState<{ applicable: boolean; conflicts: Array<{ path: string; code: string; message: string }> } | null>(null);
  const [relationships, setRelationships] = useState<CodeRelationship[] | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [showQuickOpen, setShowQuickOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState("");
const [pendingNew, setPendingNew] = useState<string | null>(null);
const [renameDraft, setRenameDraft] = useState<{ path: string; value: string } | null>(null);
const [deleteDraft, setDeleteDraft] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [showDiagnostics, setShowDiagnostics] = useState(true);
  const [settings, setSettings] = useState(() =>
    loadJson(SETTINGS_KEY, {
      fontSize: 13,
      tabSize: 4,
      wordWrap: "off" as "off" | "on",
      minimap: false,
      theme: "owvn-dark",
      saveShortcut: DEFAULT_SHORTCUTS.save,
      quickOpenShortcut: DEFAULT_SHORTCUTS.quickOpen,
      searchShortcut: DEFAULT_SHORTCUTS.search,
    })
  );
  const tabsRef = useRef<Tab[]>([]);
  tabsRef.current = tabs;
  const activeRef = useRef<string | null>(activePath);
  activeRef.current = activePath;
  const workspaceLoadingRef = useRef(false);

  const activeTab = tabs.find((tab) => tab.path === activePath) || null;
  const anyDirty = tabs.some((tab) => tab.text !== tab.savedText);
  useDirtyGuard("advanced-editor", anyDirty);

  useEffect(() => {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  }, [settings]);

  const notify = (message: string) => {
    setNotice(message);
    window.setTimeout(() => setNotice(null), 2600);
  };

  const remember = useCallback((path: string) => {
    setRecent((current) => {
      const next = [path, ...current.filter((item) => item !== path)].slice(0, 16);
      localStorage.setItem(RECENT_KEY, JSON.stringify(next));
      return next;
    });
  }, []);

  const refreshFiles = useCallback(async () => {
    const result = await invoke<{ files: CodeFileInfo[] }>("code.files");
    setFiles(result.files);
    return result.files;
  }, []);

  const openPath = useCallback(
    async (path: string, location?: { line: number; column: number }) => {
      setError(null);
      try {
        let opened = tabsRef.current.find((tab) => tab.path === path);
        if (!opened) {
          opened = { ...(await invoke<CodeFile>("code.read", { path })), savedText: "" };
          opened.savedText = opened.text;
          setTabs((current) => (current.some((tab) => tab.path === opened!.path) ? current : [...current, opened as Tab]));
        }
        setActivePath(path);
        remember(path);
        if (location) {
          setReveal({ path, line: location.line, column: location.column, nonce: Date.now() });
        }
      } catch (caught) {
        setError((caught as Error).message);
      }
    },
    [remember]
  );

  const loadWorkspace = useCallback(async () => {
    if (workspaceLoadingRef.current) return;
    workspaceLoadingRef.current = true;
    setLoading(true);
    setError(null);
    try {
      await refreshFiles();
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setLoading(false);
      workspaceLoadingRef.current = false;
    }
  }, [refreshFiles]);

  useEffect(() => {
    void loadWorkspace();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot.root]);

  useEffect(() => {
    if (!files.length || tabsRef.current.length) return;
    const name = localStorage.getItem(ACTIVE_KEY) || "";
    const preferred =
      files.find((file) => file.path === name) ||
      files.find((file) => file.path.endsWith("game/script.rpy")) ||
      files.find((file) => file.path === "custom/README.md") ||
      files.find((file) => file.editable) ||
      files[0];
    if (preferred) void openPath(preferred.path);
  }, [files, openPath]);

  useEffect(() => {
    if (activePath) localStorage.setItem(ACTIVE_KEY, activePath);
  }, [activePath]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (shortcutMatches(event, settings.quickOpenShortcut)) {
        event.preventDefault();
        setShowQuickOpen(true);
      } else if (shortcutMatches(event, settings.searchShortcut)) {
        event.preventDefault();
        setSideTab("search");
      } else if (shortcutMatches(event, settings.saveShortcut)) {
        if (!activeRef.current) return;
        event.preventDefault();
        void saveTab(activeRef.current);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings.quickOpenShortcut, settings.searchShortcut, settings.saveShortcut]);
  const updateText = useCallback((path: string, text: string) => {
    setTabs((current) => current.map((tab) => (tab.path === path ? { ...tab, text } : tab)));
  }, []);

  const closeTab = (path: string) => {
    const tab = tabsRef.current.find((item) => item.path === path);
    if (tab && tab.text !== tab.savedText && !window.confirm("Discard unsaved changes in " + path + "?")) return;
    const index = tabsRef.current.findIndex((item) => item.path === path);
    const next = tabsRef.current.filter((item) => item.path !== path);
    setTabs(next);
    setActiveDiagnostics((current) => current.filter((item) => item.path !== path));
    if (activePath === path) {
      const fallback = next[Math.max(0, Math.min(index, next.length - 1))];
      setActivePath(fallback ? fallback.path : null);
    }
  };

  const saveTab = async (path: string): Promise<boolean> => {
    const tab = tabsRef.current.find((item) => item.path === path);
    if (!tab || !tab.editable) {
      setError("Only files under custom/ are editable.");
      return false;
    }
    setSaving(true);
    setError(null);
    const savedText = tab.text;
    try {
      const result = await invoke<{ path: string; revision: string; size: number; backup: string | null }>("advanced.write", {
        path,
        text: savedText,
        baseHash: tab.revision,
      });
      setTabs((current) =>
        current.map((item) =>
          item.path === path
            ? { ...item, savedText, revision: result.revision, size: result.size }
            : item
        )
      );
      notify("Saved " + path);
      await refreshFiles();
      onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
      return true;
    } catch (caught) {
      setError((caught as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  };

  const saveAll = async () => {
    const dirty = tabsRef.current.filter((tab) => tab.editable && tab.text !== tab.savedText);
    for (const tab of dirty) {
      if (!(await saveTab(tab.path))) return;
    }
    if (dirty.length) notify("Saved " + dirty.length + " file(s)");
  };

  const createFile = async (raw?: string) => {
    const answer = (raw ?? pendingNew ?? "").trim();
    if (!answer) return;
    let path = answer.trim().replace(/\\/g, "/").replace(/^\.?\//, "");
    path = /^custom\//i.test(path) ? "custom/" + path.slice(7) : "custom/" + path;
    if (!/\.(rpy|py|json|md|txt)$/i.test(path)) {
      setError("Custom files must end in .rpy, .py, .json, .md, or .txt.");
      return;
    }
    if (files.some((file) => file.path.toLowerCase() === path.toLowerCase())) {
      setError("That file already exists.");
      return;
    }
    setSaving(true);
    try {
      const result = await invoke<{ path: string }>("advanced.write", { path, text: "" });
      await refreshFiles();
      onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
      await openPath(result.path);
      setPendingNew(null);
notify("Created " + result.path);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const applyPreview = async (value: CodeChangePreview, after?: (applied: CodeChangeApply) => void) => {
    if (!value.token || !value.applicable) return;
    const message =
      "Apply " + value.summary.fileCount + " file change(s)? " +
      value.summary.created + " create, " + value.summary.updated + " update, " + value.summary.deleted + " delete. " +
      "A backup is written first.";
    if (!window.confirm(message)) return;
    setSaving(true);
    setError(null);
    try {
      const applied = await invoke<CodeChangeApply>("code.changes.apply", { token: value.token });
      const byPath = new Map(value.files.map((file) => [file.path, file]));
      setTabs((current) =>
        current
          .filter((tab) => byPath.get(tab.path)?.action !== "delete")
          .map((tab) => {
            const change = byPath.get(tab.path);
            if (!change || change.action === "delete") return tab;
            return {
              ...tab,
              text: change.text ?? tab.text,
              savedText: change.text ?? tab.text,
              revision: change.afterRevision,
              size: change.afterBytes,
            };
          })
      );
      setActivePath((current) => (current && byPath.get(current)?.action === "delete" ? null : current));
      setPreview(null);
      notify("Applied change set; backup " + (applied.backup || "written"));
      await refreshFiles();
      onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
      after?.(applied);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const reviewChanges = async () => {
    const dirty = tabsRef.current.filter((tab) => tab.editable && tab.text !== tab.savedText);
    if (!dirty.length) {
      setError("There are no unsaved editable changes to review.");
      return;
    }
    try {
      const result = await invoke<CodeChangePreview>("code.changes.preview", {
        files: dirty.map((tab) => ({ path: tab.path, text: tab.text, baseHash: tab.revision })),
      });
      setPreview(result);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const renameActive = async (raw?: string) => {
 const tab = activeTab;
    if (!tab || !tab.editable) return;
    const answer = (raw ?? renameDraft?.value ?? "").trim();
    if (!answer) return;
    let next = answer.trim().replace(/\\/g, "/").replace(/^\.?\//, "");
    next = /^custom\//i.test(next) ? "custom/" + next.slice(7) : "custom/" + next;
    if (next === tab.path) return;
    if (!/\.(rpy|py|json|md|txt)$/i.test(next)) {
      setError("Custom files must end in .rpy, .py, .json, .md, or .txt.");
      return;
    }
    try {
      const result = await invoke<CodeChangePreview>("code.changes.preview", {
        files: [
          { path: next, text: tab.text },
          { path: tab.path, delete: true, baseHash: tab.revision },
        ],
      });
      if (!result.applicable) {
        setPreview(result);
        return;
      }
      const target = result.files.find((file) => file.path === next);
      const source = { ...tab };
      await applyPreview(result, () => {
        setTabs((current) => {
          if (current.some((item) => item.path === next)) return current;
          return [
            ...current,
            {
              ...source,
              path: next,
              revision: target?.afterRevision || source.revision,
              savedText: source.text,
            },
          ];
        });
        setActivePath(next);
        setRenameDraft(null);
notify("Renamed to " + next);
      });
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const deleteActive = async (path?: string) => {
 const targetPath = path || activePath || "";
 const tab = tabsRef.current.find((item) => item.path === targetPath);
    if (!tab || !tab.editable) return;
    setDeleteDraft(null);
    try {
      const result = await invoke<CodeChangePreview>("code.changes.preview", {
        files: [{ path: tab.path, delete: true, baseHash: tab.revision }],
      });
      if (!result.applicable) {
        setPreview(result);
        return;
      }
      await applyPreview(result, () => notify("Deleted " + tab.path));
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const runDiagnostics = async () => {
    setChecking(true);
    setError(null);
    try {
      const result = await invoke<CodeDiagnosticsResult>("code.diagnostics");
      setProjectDiagnostics(result);
      setShowDiagnostics(true);
      notify(result.summary.blocking ? "Found " + result.summary.blocking + " blocking issue(s)" : "No blocking diagnostics");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    if (!activeTab || activeTab.size > 512_000) return undefined;
    const timer = window.setTimeout(() => {
      void invoke<CodeDiagnosticsResult>("code.diagnostics", {
        paths: [activeTab.path],
        texts: { [activeTab.path]: activeTab.text },
      })
        .then((result) => {
          setActiveDiagnostics((current) => [
            ...current.filter((item) => item.path !== activeTab.path),
            ...result.diagnostics,
          ]);
        })
        .catch(() => undefined);
    }, 700);
    return () => window.clearTimeout(timer);
  }, [activeTab?.path, activeTab?.text, activeTab?.size]);

  const runLint = async () => {
    const customCode = snapshot.summary.customCode || [];
    if (
      customCode.length &&
      !window.confirm(
        "This project contains " + customCode.length + " custom code file(s). " +
          "Ren'Py lint compiles and runs this code with your user account. Continue only if you trust it."
      )
    ) {
      return;
    }
    setChecking(true);
    setError(null);
    try {
      const result = await invoke<{ ok?: boolean; diagnostics?: LintDiagnostic[] }>("project.lint", {
        sdk: sdkPath || "",
        acknowledgeCustomCode: customCode.length ? true : undefined,
      });
      const diagnostics = Array.isArray(result.diagnostics) ? result.diagnostics : [];
      setLint({ ok: result.ok !== false && diagnostics.length === 0, diagnostics });
      setShowDiagnostics(true);
      onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
      notify(result.ok === false || diagnostics.length ? "Ren'Py lint found problems." : "Ren'Py lint passed.");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setChecking(false);
    }
  };

  const runSearch = async () => {
    if (!searchQuery.trim()) return;
    setSearchBusy(true);
    setError(null);
    try {
      const result = await invoke<CodeSearchResult>("code.search", {
        query: searchQuery,
        caseSensitive: searchOptions.caseSensitive,
        wholeWord: searchOptions.wholeWord,
        regex: searchOptions.regex,
        owners: searchOwners.length ? searchOwners : undefined,
        limit: 400,
      });
      setSearchResult(result);
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSearchBusy(false);
    }
  };

  const loadHistory = async () => {
    try {
      const result = await invoke<{ changeSets: CodeChangeSetInfo[] }>("code.changes.list");
      setHistory(result.changeSets);
      setHistoryDetail(null);
      setUndoPreview(null);
      setShowHistory(true);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const showHistoryDetail = async (name: string) => {
    try {
      const detail = await invoke<CodeChangeSetDetail>("code.changes.show", { changeSet: name });
      setHistoryDetail(detail);
      setHistoryFiles(detail.files.map((file) => file.path));
      setUndoPreview(null);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const previewUndo = async () => {
    if (!historyDetail) return;
    const affectedDirty = tabsRef.current.filter(
      (tab) => historyFiles.includes(tab.path) && tab.text !== tab.savedText
    );
    if (affectedDirty.length) {
      setError("Save or discard open editor changes before reverting these files.");
      return;
    }
    try {
      const result = await invoke<{ applicable: boolean; conflicts: Array<{ path: string; code: string; message: string }> }>(
        "code.changes.undo",
        { changeSet: historyDetail.name, files: historyFiles, apply: false }
      );
      setUndoPreview(result);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const applyUndo = async () => {
    if (!historyDetail || !undoPreview?.applicable) return;
    if (!window.confirm("Revert " + historyFiles.length + " file(s) from this change set?")) return;
    try {
      await invoke("code.changes.undo", { changeSet: historyDetail.name, files: historyFiles, apply: true });
      const affected = new Set(historyFiles);
      for (const tab of tabsRef.current.filter((item) => affected.has(item.path))) {
        try {
          const opened = await invoke<CodeFile>("code.read", { path: tab.path });
          setTabs((current) =>
            current.map((item) =>
              item.path === tab.path ? { ...opened, savedText: opened.text } : item
            )
          );
        } catch {
          setTabs((current) => current.filter((item) => item.path !== tab.path));
          setActivePath((current) => (current === tab.path ? null : current));
        }
      }
      setShowHistory(false);
      setHistoryDetail(null);
      setUndoPreview(null);
      notify("Reverted selected change set files");
      await refreshFiles();
      onSnapshot(await invoke<ProjectSnapshot>("project.snapshot"));
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const loadRelationships = async () => {
    try {
      const result = await invoke<{ records: CodeRelationship[] }>("code.relationships");
      setRelationships(result.records);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const updateSetting = <K extends keyof typeof settings>(key: K, value: (typeof settings)[K]) => {
    setSettings((current) => ({ ...current, [key]: value }));
  };

  const shortcutSetting = (key: "saveShortcut" | "quickOpenShortcut" | "searchShortcut", value: string) => {
    if (!parseShortcut(value)) {
      setError("Shortcut must look like Ctrl+S, Ctrl+Shift+F, or Alt+Enter.");
      return;
    }
    updateSetting(key, value);
    setError(null);
  };

  const visibleFiles = useMemo(
    () =>
      files.filter((file) => {
        if (kind !== "all" && file.owner !== kind) return false;
        return file.path.toLowerCase().includes(filter.toLowerCase());
      }),
    [files, filter, kind]
  );

  const quickFiles = useMemo(() => {
    const query = quickQuery.toLowerCase();
    return files.filter((file) => !query || file.path.toLowerCase().includes(query)).slice(0, 80);
  }, [files, quickQuery]);

  const shownDiagnostics = useMemo(() => {
    if (projectDiagnostics) return projectDiagnostics.diagnostics;
    return activeDiagnostics;
  }, [projectDiagnostics, activeDiagnostics]);

  const diagnosticCount = (severity: string) =>
    shownDiagnostics.filter((item) => item.severity === severity).length;

  const lintDiagnostics = useMemo(() => (lint?.diagnostics || []).map(toDiagnostic), [lint]);
  const allDiagnostics = useMemo(
    () => [...shownDiagnostics, ...lintDiagnostics],
    [shownDiagnostics, lintDiagnostics]
  );

  const editorDocuments: EditorDocument[] = tabs.map((tab) => ({
    path: tab.path,
    text: tab.text,
    owner: tab.owner,
    editable: tab.editable,
  }));

  const openLocation = (location: CodeLocation) => {
    void openPath(location.path, { line: location.line, column: location.column });
  };

  return (
    <div className="advanced-view stage12">
      <div className="page-head">
        <div>
          <span className="eyebrow">Stage 12 · advanced development environment</span>
          <h1>Author, navigate, diagnose, review</h1>
          <p className="muted">
            Monaco source editing for hand-authored <span className="mono">custom/</span> files,
            read-only generated and authored sources, project code search, local diagnostics,
            and revision-checked change sets.
          </p>
        </div>
        <div className="button-row">
          <button className="button small" onClick={() => void loadHistory()} disabled={saving}>
            Change history
          </button>
          <button className="button small" onClick={() => void reviewChanges()} disabled={saving}>
            Review changes
          </button>
          <button className="button small" onClick={() => setPendingNew("custom/extra.rpy")} disabled={saving}>
            New file
          </button>
          <button className="button small" onClick={() => setShowSettings(true)}>
            Settings
          </button>
          <button className="button small ghost" onClick={() => void loadWorkspace()} disabled={loading}>
            {loading ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert ok">{notice}</div>}
      <div className="advanced-shell">
        <aside className="advanced-sidebar">
          <div className="side-tabs">
            {(["files", "search", "changes", "history"] as SideTab[]).map((item) => (
              <button
                key={item}
                className={"side-tab" + (sideTab === item ? " active" : "")}
                onClick={() => setSideTab(item)}
              >
                {item}
              </button>
            ))}
          </div>
          {sideTab === "files" && (
            <div className="side-body">
              {pendingNew !== null && (
                <div className="new-file-row">
                  <input
                    autoFocus
                    value={pendingNew}
                    aria-label="New custom file path"
                    onChange={(event) => setPendingNew(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") void createFile(pendingNew);
                      if (event.key === "Escape") setPendingNew(null);
                    }}
                  />
                  <button className="button tiny primary" onClick={() => void createFile(pendingNew)}>Create</button>
                  <button className="button tiny ghost" onClick={() => setPendingNew(null)}>Cancel</button>
                </div>
              )}
              <div className="file-filters">
                <input
                  placeholder="Filter files"
                  value={filter}
                  onChange={(event) => setFilter(event.target.value)}
                />
                <select value={kind} onChange={(event) => setKind(event.target.value)}>
                  <option value="all">all</option>
                  <option value="custom">custom</option>
                  <option value="authored">authored</option>
                  <option value="generated">generated</option>
                </select>
              </div>
              {recent.length > 0 && (
                <div className="recent-block">
                  <div className="side-label">Recent</div>
                  {recent.slice(0, 6).map((path) => (
                    <button key={path} className="recent-item mono" onClick={() => void openPath(path)} title={path}>
                      {path}
                    </button>
                  ))}
                </div>
              )}
              <div className="side-label">Project sources · {visibleFiles.length}</div>
              <div className="file-list">
                {visibleFiles.map((file) => (
                  <button
                    key={file.path}
                    className={"file-item" + (activePath === file.path ? " active" : "")}
                    onClick={() => void openPath(file.path)}
                    title={file.path}
                  >
                    <span className="file-path">{file.path}</span>
                    <span className="file-meta">
                      <span className={"owner-tag " + file.owner}>{OWNER_LABELS[file.owner]}</span>
                      {tabs.some((tab) => tab.path === file.path && tab.text !== tab.savedText) && (
                        <span className="dirty-dot" title="unsaved changes" />
                      )}
                      <span className="file-size">{formatBytes(file.size)}</span>
                    </span>
                  </button>
                ))}
                {!visibleFiles.length && <p className="empty">No files match.</p>}
              </div>
            </div>
          )}
          {sideTab === "search" && (
            <div className="side-body search-side">
              <div className="search-box">
                <input
                  autoFocus
                  placeholder="Search project code"
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") void runSearch();
                  }}
                />
                <button className="button small" onClick={() => void runSearch()} disabled={searchBusy}>
                  {searchBusy ? "Searching…" : "Search"}
                </button>
              </div>
              <div className="search-options">
                <label><input type="checkbox" checked={searchOptions.caseSensitive} onChange={(event) => setSearchOptions((current) => ({ ...current, caseSensitive: event.target.checked }))} /> Case</label>
                <label><input type="checkbox" checked={searchOptions.wholeWord} onChange={(event) => setSearchOptions((current) => ({ ...current, wholeWord: event.target.checked }))} /> Word</label>
                <label><input type="checkbox" checked={searchOptions.regex} onChange={(event) => setSearchOptions((current) => ({ ...current, regex: event.target.checked }))} /> Regex</label>
              </div>
              <div className="search-options owners">
                {(["custom", "authored", "generated"] as const).map((owner) => (
                  <label key={owner}>
                    <input
                      type="checkbox"
                      checked={searchOwners.includes(owner)}
                      onChange={(event) =>
                        setSearchOwners((current) =>
                          event.target.checked ? [...current, owner] : current.filter((item) => item !== owner)
                        )
                      }
                    />
                    {owner}
                  </label>
                ))}
              </div>
              {searchResult && (
                <div className="search-results">
                  <div className="side-label">{searchResult.totalMatchCount} match(es) · {searchResult.fileCount} file(s)</div>
                  {searchResult.files.map((file) => (
                    <div className="search-file" key={file.path}>
                      <div className="search-file-head">
                        <span className="mono">{file.path}</span>
                        <span className={"owner-tag " + file.owner}>{file.owner}</span>
                      </div>
                      {file.matches.map((match, index) => (
                        <button
                          key={index}
                          className="search-hit mono"
                          onClick={() => void openPath(file.path, { line: match.line, column: match.column })}
                        >
                          <span className="hit-loc">{match.line}:{match.column}</span>
                          <span className="hit-text">{match.preview || match.text}</span>
                        </button>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
          {sideTab === "changes" && (
            <div className="side-body">
              <div className="side-label">Unsaved editable changes</div>
              {tabs.filter((tab) => tab.editable && tab.text !== tab.savedText).map((tab) => (
                <button key={tab.path} className="change-item" onClick={() => setActivePath(tab.path)}>
                  <span className="mono">{tab.path}</span>
                  <span className="dirty-dot" />
                </button>
              ))}
              {!tabs.some((tab) => tab.editable && tab.text !== tab.savedText) && (
                <p className="empty">No unsaved changes. Edit an author-owned file, then review before applying.</p>
              )}
              <button className="button small primary" onClick={() => void reviewChanges()} disabled={saving}>
                Preview all changes
              </button>
              <button className="button small" onClick={() => void loadHistory()}>
                Open change history
              </button>
              <div className="side-label spaced">Generated ↔ authored map</div>
              <button className="button small" onClick={() => void loadRelationships()}>
                Show relationships
              </button>
            </div>
          )}
          {sideTab === "history" && (
            <div className="side-body">
              <div className="side-label">Applied change sets</div>
              <button className="button small" onClick={() => void loadHistory()} disabled={saving}>
                Refresh history
              </button>
              {history.map((item) => (
                <button key={item.name} className="history-item" onClick={() => void loadHistory().then(() => showHistoryDetail(item.name))}>
                  <span className="mono">{item.name}</span>
                  <span className="muted">{new Date(item.createdAt).toLocaleString()} · {item.summary.fileCount} file(s)</span>
                </button>
              ))}
              {!history.length && <p className="empty">No change sets yet.</p>}
            </div>
          )}
        </aside>
        <section className="code-panel stage12-code">
          <div className="tab-strip">
            {tabs.map((tab) => (
              <div
                key={tab.path}
                className={"editor-tab" + (tab.path === activePath ? " active" : "") + (tab.editable ? "" : " readonly")}
                onClick={() => setActivePath(tab.path)}
                title={tab.path + (tab.editable ? "" : " · read-only")}
              >
                <span className="tab-label mono">{tab.path.split("/").pop()}</span>
                {tab.text !== tab.savedText && <span className="dirty-dot" />}
                {!tab.editable && <span className="readonly-mark">RO</span>}
                <button
                  className="tab-close"
                  onClick={(event) => {
                    event.stopPropagation();
                    closeTab(tab.path);
                  }}
                  aria-label={"Close " + tab.path}
                >
                  ×
                </button>
              </div>
            ))}
            {!tabs.length && <span className="tab-empty">No open files</span>}
          </div>
          <div className="editor-tools">
            <div className="editor-tools-left">
              <button className="button tiny" onClick={() => void saveTab(activeTab?.path || "")} disabled={!activeTab?.editable || !activeTab || activeTab.text === activeTab.savedText || saving}>
                Save
              </button>
              <button className="button tiny" onClick={() => void saveAll()} disabled={saving || !anyDirty}>
                Save all
              </button>
              <button className="button tiny" onClick={() => activeTab && setRenameDraft({ path: activeTab.path, value: activeTab.path })} disabled={!activeTab?.editable || saving}>
                Rename
              </button>
              <button className="button tiny danger" onClick={() => setDeleteDraft(activeTab?.path || null)} disabled={!activeTab?.editable || saving}>
                Delete
              </button>
              <span className="tool-divider" />
              <button className="button tiny" onClick={() => setShowQuickOpen(true)} title={settings.quickOpenShortcut}>
                Quick open
              </button>
              <button className="button tiny" onClick={() => setSideTab("search")} title={settings.searchShortcut}>
                Code search
              </button>
              <button className="button tiny" onClick={() => void runDiagnostics()} disabled={checking}>
                {checking ? "Checking…" : "Diagnostics"}
              </button>
              <button className="button tiny" onClick={() => void runLint()} disabled={checking}>
                Ren'Py lint
              </button>
            </div>
            <div className="editor-tools-right mono">
              {activeTab ? (
                <>
                  <span>{activeTab.language}</span>
                  <span>{activeTab.editable ? "editable" : "read-only"}</span>
                  <span>{formatBytes(activeTab.size)}</span>
                </>
              ) : null}
            </div>
          </div>
          <div className="editor-area">
            {activeTab ? (
              <div className="code-editor" aria-label={"Editing " + (activeTab?.path || "")}>
                <CodeEditor
                  documents={editorDocuments}
                activePath={activePath}
                diagnostics={allDiagnostics}
                reveal={reveal}
                fontSize={settings.fontSize}
                tabSize={settings.tabSize}
                wordWrap={settings.wordWrap}
                minimap={settings.minimap}
                theme={settings.theme}
                saveShortcut={settings.saveShortcut}
                quickOpenShortcut={settings.quickOpenShortcut}
                searchShortcut={settings.searchShortcut}
                onTextChange={updateText}
                onSave={(path) => void saveTab(path)}
                onQuickOpen={() => setShowQuickOpen(true)}
                onSearch={() => setSideTab("search")}
                onCursor={(_path, line, column, selected) => setCursor({ line, column, selected })}
                onOpenLocation={openLocation}
                />
              </div>
            ) : (
              <div className="editor-empty">
                <h3>Open a file to begin</h3>
                <p>Select a source from the project tree. Custom files are editable; generated build output and authored content stay read-only.</p>
                <button className="button" onClick={() => setShowQuickOpen(true)}>Quick open</button>
              </div>
            )}
          </div>
          <div className="editor-status">
            <span className="mono">{activeTab ? activeTab.path : "no file"}</span>
            <span className="mono">
              Ln {cursor.line}, Col {cursor.column}
              {cursor.selected ? " · " + cursor.selected + " selected" : ""}
            </span>
            <span className={"status-dirty" + (anyDirty ? " on" : "")}>
              {anyDirty ? "unsaved changes" : "saved"}
            </span>
          </div>
          <div className={"diagnostics-panel" + (allDiagnostics.length ? " has-issues" : "")}>
            <button className="diagnostics-head" onClick={() => setShowDiagnostics((value) => !value)}>
              <span><strong>Diagnostics</strong> {allDiagnostics.length} item(s)</span>
              <span className="diag-counts">
                <span className="danger-text">{diagnosticCount("error")} error</span>
                <span className="warn-text">{diagnosticCount("warning")} warning</span>
                <span>{showDiagnostics ? "hide" : "show"}</span>
              </span>
            </button>
            {showDiagnostics && (
              <div className="diagnostics-body">
                {allDiagnostics.length ? (
                  allDiagnostics.map((item, index) => (
                    <button
                      key={item.path + ":" + item.line + ":" + item.code + ":" + index}
                      className="diagnostic-row"
                      onClick={() => {
                        if (item.path) void openPath(item.path, { line: item.line, column: item.column });
                      }}
                    >
                      <span className={"diag-severity " + item.severity}>{item.severity}</span>
                      <span className="mono diag-loc">{item.path}:{item.line}:{item.column}</span>
                      <span className="diag-code">{item.code}</span>
                      <span className="diag-message">{item.message}</span>
                      <span className={"diag-source " + item.source}>{item.source}</span>
                    </button>
                  ))
                ) : (
                  <p className="empty">No diagnostics. Local parsing updates as you type; run Diagnostics or Ren'Py lint for a project-wide sweep.</p>
                )}
              </div>
            )}
          </div>
        </section>
      </div>

      {showQuickOpen && (
        <div className="modal-backdrop" onClick={() => setShowQuickOpen(false)}>
          <div className="modal quick-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <h2>Quick open</h2>
              <span className="mono muted">{settings.quickOpenShortcut}</span>
            </div>
            <input
              autoFocus
              placeholder="Type a file path"
              value={quickQuery}
              onChange={(event) => setQuickQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && quickFiles[0]) {
                  void openPath(quickFiles[0].path);
                  setShowQuickOpen(false);
                  setQuickQuery("");
                }
                if (event.key === "Escape") setShowQuickOpen(false);
              }}
            />
            <div className="quick-list">
              {quickFiles.map((file) => (
                <button
                  key={file.path}
                  className="quick-item"
                  onClick={() => {
                    void openPath(file.path);
                    setShowQuickOpen(false);
                    setQuickQuery("");
                  }}
                >
                  <span className="mono">{file.path}</span>
                  <span className={"owner-tag " + file.owner}>{file.owner}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {preview && (
        <div className="modal-backdrop" onClick={() => setPreview(null)}>
          <div className="modal diff-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2>Change preview</h2>
                <p className="muted">
                  {preview.summary.fileCount} file(s) · {preview.summary.created} create · {preview.summary.updated} update · {preview.summary.deleted} delete · {preview.summary.conflictCount} conflict
                </p>
              </div>
              <button className="button small ghost" onClick={() => setPreview(null)}>Close</button>
            </div>
            {preview.conflicts.length > 0 && (
              <div className="alert error">
                {preview.conflicts.map((item) => (
                  <div key={item.path}><strong className="mono">{item.path}</strong> {item.message}</div>
                ))}
              </div>
            )}
            <div className="diff-list">
              {preview.files.map((file) => (
                <details key={file.path} open>
                  <summary>
                    <span className={"action-tag " + file.action}>{file.action}</span>
                    <span className="mono">{file.path}</span>
                    <span className={"owner-tag " + file.owner}>{file.owner}</span>
                  </summary>
                  <pre className="diff-body">{file.diff || "(no textual diff)"}</pre>
                </details>
              ))}
            </div>
            <div className="modal-actions">
              <span className="muted">A backup and undo journal are written before changes touch disk.</span>
              <button
                className="button primary"
                disabled={!preview.applicable || saving}
                onClick={() => void applyPreview(preview)}
              >
                {saving ? "Applying…" : "Apply change set"}
              </button>
            </div>
          </div>
        </div>
      )}

      {renameDraft && (
<div className="modal-backdrop" onClick={() => setRenameDraft(null)}>
<div className="modal prompt-modal" onClick={(event) => event.stopPropagation()}>
<div className="modal-head">
<h2>Rename custom file</h2>
<button className="button small ghost" onClick={() => setRenameDraft(null)}>Close</button>
</div>
<input
autoFocus
value={renameDraft.value}
aria-label="Rename custom file to"
onChange={(event) => setRenameDraft({ ...renameDraft, value: event.target.value })}
onKeyDown={(event) => {
if (event.key === "Enter") void renameActive(renameDraft.value);
if (event.key === "Escape") setRenameDraft(null);
}}
/>
<div className="modal-actions">
<button className="button small" onClick={() => setRenameDraft(null)}>Cancel</button>
<button className="button small primary" onClick={() => void renameActive(renameDraft.value)}>Rename</button>
</div>
</div>
</div>
)}
 {deleteDraft && (
 <div className="modal-backdrop" onClick={() => setDeleteDraft(null)}>
 <div className="modal delete-modal" onClick={(event) => event.stopPropagation()}>
 <div className="modal-head">
 <h2>Delete custom file</h2>
 <button className="button small ghost" onClick={() => setDeleteDraft(null)}>Close</button>
 </div>
 <p className="muted">{deleteDraft}</p>
 <p className="hint">A backup is written before the file is removed.</p>
 <div className="modal-actions">
 <button className="button small" onClick={() => setDeleteDraft(null)}>Cancel</button>
 <button className="button small danger" onClick={() => void deleteActive(deleteDraft)}>Delete file</button>
 </div>
 </div>
 </div>
 )}

{showSettings && (
        <div className="modal-backdrop" onClick={() => setShowSettings(false)}>
          <div className="modal settings-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <h2>Editor settings</h2>
              <button className="button small ghost" onClick={() => setShowSettings(false)}>Close</button>
            </div>
            <div className="settings-grid">
              <label>Font size<input type="number" min={10} max={24} value={settings.fontSize} onChange={(event) => updateSetting("fontSize", Math.max(10, Math.min(24, Number(event.target.value) || 13)))} /></label>
              <label>Tab size<select value={settings.tabSize} onChange={(event) => updateSetting("tabSize", Number(event.target.value))}><option value={2}>2</option><option value={4}>4</option><option value={8}>8</option></select></label>
              <label>Word wrap<select value={settings.wordWrap} onChange={(event) => updateSetting("wordWrap", event.target.value as "off" | "on")}><option value="off">off</option><option value="on">on</option></select></label>
              <label>Minimap<select value={settings.minimap ? "on" : "off"} onChange={(event) => updateSetting("minimap", event.target.value === "on")}><option value="off">off</option><option value="on">on</option></select></label>
              <label>Theme<select value={settings.theme} onChange={(event) => updateSetting("theme", event.target.value)}><option value="owvn-dark">dark</option><option value="owvn-light">light</option></select></label>
            </div>
            <h3>Keyboard shortcuts</h3>
            <p className="muted">Shortcuts use Ctrl/Cmd, Alt, Shift, and one key. Changes apply to the editor immediately.</p>
            <div className="settings-grid">
              <label>Save<input defaultValue={settings.saveShortcut} onBlur={(event) => shortcutSetting("saveShortcut", event.target.value)} /><span className="field-hint">{settings.saveShortcut}</span></label>
              <label>Quick open<input defaultValue={settings.quickOpenShortcut} onBlur={(event) => shortcutSetting("quickOpenShortcut", event.target.value)} /><span className="field-hint">{settings.quickOpenShortcut}</span></label>
              <label>Code search<input defaultValue={settings.searchShortcut} onBlur={(event) => shortcutSetting("searchShortcut", event.target.value)} /><span className="field-hint">{settings.searchShortcut}</span></label>
            </div>
            <p className="muted">Generated sources remain read-only. A 512 KB per-file safety limit keeps the editor responsive.</p>
          </div>
        </div>
      )}

      {showHistory && (
        <div className="modal-backdrop" onClick={() => setShowHistory(false)}>
          <div className="modal history-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2>Code change history</h2>
                <p className="muted">Reviewed change sets with backups. Revert individual files or the whole set.</p>
              </div>
              <button className="button small ghost" onClick={() => setShowHistory(false)}>Close</button>
            </div>
            <div className="history-layout">
              <div className="history-list">
                {history.map((item) => (
                  <button
                    key={item.name}
                    className={"history-entry" + (historyDetail?.name === item.name ? " active" : "")}
                    onClick={() => void showHistoryDetail(item.name)}
                  >
                    <span className="mono">{item.name}</span>
                    <span className="muted">{new Date(item.createdAt).toLocaleString()}</span>
                    <span className="muted">{item.summary.fileCount} file(s) · {item.summary.updated} update · {item.summary.created} create · {item.summary.deleted} delete</span>
                  </button>
                ))}
                {!history.length && <p className="empty">No applied change sets yet.</p>}
              </div>
              <div className="history-detail">
                {historyDetail ? (
                  <>
                    <div className="history-detail-head">
                      <span className="mono">{historyDetail.name}</span>
                      <span className="muted">backup: {historyDetail.backup || "(none)"}</span>
                    </div>
                    <div className="history-files">
                      {historyDetail.files.map((file) => (
                        <label key={file.path} className="history-file">
                          <input
                            type="checkbox"
                            checked={historyFiles.includes(file.path)}
                            onChange={(event) =>
                              setHistoryFiles((current) =>
                                event.target.checked ? [...current, file.path] : current.filter((path) => path !== file.path)
                              )
                            }
                          />
                          <span className={"action-tag " + file.action}>{file.action}</span>
                          <span className="mono">{file.path}</span>
                        </label>
                      ))}
                    </div>
                    <div className="diff-list compact">
                      {historyDetail.files.filter((file) => historyFiles.includes(file.path)).map((file) => (
                        <details key={file.path}>
                          <summary><span className="mono">{file.path}</span></summary>
                          <pre className="diff-body">{file.diff || "(no textual diff)"}</pre>
                        </details>
                      ))}
                    </div>
                    {undoPreview && (
                      <div className={"alert " + (undoPreview.applicable ? "ok" : "error")}>
                        {undoPreview.applicable
                          ? "Revert preview is applicable for " + historyFiles.length + " file(s)."
                          : undoPreview.conflicts.map((item) => item.path + ": " + item.message).join(" ")}
                      </div>
                    )}
                    <div className="modal-actions">
                      <button className="button small" onClick={() => void previewUndo()} disabled={!historyFiles.length}>
                        Preview revert
                      </button>
                      <button className="button small danger" onClick={() => void applyUndo()} disabled={!undoPreview?.applicable}>
                        Revert selected files
                      </button>
                    </div>
                  </>
                ) : (
                  <p className="empty">Select a change set to inspect its per-file diffs and preview a revert.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {relationships && (
        <div className="modal-backdrop" onClick={() => setRelationships(null)}>
          <div className="modal relationship-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2>Generated ↔ authored relationships</h2>
                <p className="muted">Where each record is authored and which build outputs consume it.</p>
              </div>
              <button className="button small ghost" onClick={() => setRelationships(null)}>Close</button>
            </div>
            <div className="relationship-list">
              {relationships.map((item) => (
                <button
                  key={item.kind + ":" + item.recordId}
                  className="relationship-row"
                  onClick={() => void openPath(item.source)}
                >
                  <span className="owner-tag authored">{item.kindLabel}</span>
                  <span className="mono">{item.recordId}</span>
                  <span className="mono relationship-path">{item.source}</span>
                  <span className="mono muted">{item.generatedData || "-"} → {item.generatedScript || "-"}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
