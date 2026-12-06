import { useEffect, useRef, useState } from "react";
import {
  appInfo,
  coreStatus as readCoreStatus,
  createProject,
  invoke,
  onCoreStatus,
  openProject,
  pickFolder,
  refreshProject,
  type CoreStatus,
} from "./api";
import AdvancedView from "./components/AdvancedView";
import AIWriterView from "./components/AIWriterView";
import BuildView from "./components/BuildView";
import EntityWorkspace from "./components/EntityWorkspace";
import Overview from "./components/Overview";
import PresentationView from "./components/PresentationView";
import SearchView from "./components/SearchView";
import {
  KIND_LABELS,
  KIND_ORDER,
  type AppInfo,
  type EntityKind,
  type ProjectSnapshot,
} from "./types";
import { confirmDiscardChanges } from "./unsaved";

type View = "overview" | EntityKind | "presentation" | "search" | "build" | "advanced" | "ai";

const LAST_PROJECT = "owvn.lastProject";
const SDK_PATH = "owvn.sdkPath";

export default function App() {
  const [info, setInfo] = useState<AppInfo | null>(null);
  const [snapshot, setSnapshot] = useState<ProjectSnapshot | null>(null);
  const [view, setView] = useState<View>("overview");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [sdkPath, setSdkPath] = useState(() => localStorage.getItem(SDK_PATH) || "");
  const [showNew, setShowNew] = useState(false);
  const [openPath, setOpenPath] = useState("");
  const [core, setCore] = useState<CoreStatus>({ state: "starting", detail: "not started", attempt: 0 });

  const notify = (message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(null), 2400);
  };

  const navigate = (next: View) => {
    if (next === view) return;
    if (!confirmDiscardChanges("switch views")) return;
    setView(next);
  };

  const startNewProject = () => {
    if (!confirmDiscardChanges("start a new project")) return;
    setShowNew(true);
  };

  useEffect(() => {
    void (async () => {
      try {
        setInfo(await appInfo());
      } catch {
        // The main process still renders; RPC errors are surfaced on open.
      }
      const last = localStorage.getItem(LAST_PROJECT);
      if (last) {
        try {
          const project = await openProject(last);
          setSnapshot(project);
          setOpenPath(last);
        } catch {
          localStorage.removeItem(LAST_PROJECT);
        }
      }
    })();
  }, []);

  useEffect(() => {
    localStorage.setItem(SDK_PATH, sdkPath);
  }, [sdkPath]);

  useEffect(() => {
    let alive = true;
    void readCoreStatus()
      .then((status) => {
        if (alive) setCore(status);
      })
      .catch(() => undefined);
    const unsubscribe = onCoreStatus((status) => setCore(status));
    return () => {
      alive = false;
      unsubscribe();
    };
  }, []);

  const adopt = (project: ProjectSnapshot) => {
    setSnapshot(project);
    setOpenPath(project.root);
    localStorage.setItem(LAST_PROJECT, project.root);
    setView("overview");
    setError(null);
  };

  const doOpen = async (path: string, guard = true) => {
    if (!path) return;
    if (guard && !confirmDiscardChanges("open another project")) return;
    setBusy(true);
    setError(null);
    try {
      adopt(await openProject(path));
      notify("Project opened");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const browseAndOpen = async () => {
    if (!confirmDiscardChanges("open another project")) return;
    const folder = await pickFolder("Open an OWVN project folder");
    if (folder) await doOpen(folder, false);
  };

  const refresh = async () => {
    if (!snapshot) return;
    if (!confirmDiscardChanges("reload from disk")) return;
    try {
      setSnapshot(await refreshProject());
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const renderContent = () => {
    if (!snapshot) {
      return (
        <Welcome
          info={info}
          openPath={openPath}
          setOpenPath={setOpenPath}
          onOpen={doOpen}
          onBrowse={browseAndOpen}
          onNew={startNewProject}
          busy={busy}
          error={error}
        />
      );
    }
    if (view === "overview") {
      return (
        <Overview
          snapshot={snapshot}
          onSnapshot={setSnapshot}
          go={navigate}
          notify={notify}
          sdkPath={sdkPath}
        />
      );
    }
    if (view === "build") {
      return (
        <BuildView
          snapshot={snapshot}
          sdkPath={sdkPath}
          setSdkPath={setSdkPath}
          onSnapshot={setSnapshot}
        />
      );
    }
    if (view === "presentation") {
      return <PresentationView snapshot={snapshot} onSnapshot={setSnapshot} notify={notify} />;
    }
    if (view === "search") {
      return <SearchView snapshot={snapshot} onSnapshot={setSnapshot} notify={notify} />;
    }
    if (view === "advanced") {
      return (
        <AdvancedView snapshot={snapshot} sdkPath={sdkPath} onSnapshot={setSnapshot} />
      );
    }
    if (view === "ai") {
      return <AIWriterView snapshot={snapshot} onSnapshot={setSnapshot} notify={notify} />;
    }
    return (
      <EntityWorkspace
        kind={view}
        snapshot={snapshot}
        onSnapshot={setSnapshot}
        notify={notify}
      />
    );
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">OW</span>
          <div>
            <strong>Open World VN Builder</strong>
            <span>Studio · Stage 12</span>
          </div>
        </div>
        <div className="topbar-project">
          {snapshot ? (
            <>
              <span className="project-name">{snapshot.project.name}</span>
              <span className="project-path mono" title={snapshot.root}>{snapshot.root}</span>
            </>
          ) : (
            <span className="muted">No project open</span>
          )}
        </div>
        <div className="topbar-actions">
          {snapshot && (
            <button className="button ghost" onClick={refresh} title="Re-read the project from disk">Refresh</button>
          )}
          <button className="button ghost" onClick={browseAndOpen} disabled={busy}>Open</button>
          <button className="button primary" onClick={startNewProject} disabled={busy}>New project</button>
        </div>
      </header>

      {(core.state === "stopped" || core.state === "error") && (
        <div className={"core-banner " + core.state}>
          <span className="core-banner-dot" />
          <strong>{core.state === "error" ? "Core error" : "Core disconnected"}</strong>
          <span>{core.detail}</span>
          <span className="core-banner-hint">The next action retries automatically.</span>
        </div>
      )}

      <a className="skip-link" href="#studio-main">Skip to workspace</a>

      <div className="shell">
        <aside className="sidebar">
          <nav>
            <span className="nav-label">Project</span>
            <NavItem label="Overview" icon="◈" active={view === "overview"} onClick={() => navigate("overview")} />
            <NavItem
              label="Presentation"
              icon="✦"
              count={snapshot?.assets.assets.length}
              active={view === "presentation"}
              onClick={() => navigate("presentation")}
            />
            <NavItem label="Search & refactor" icon="⌕" active={view === "search"} onClick={() => navigate("search")} />
            <NavItem label="AI Writer" icon="⌁" active={view === "ai"} onClick={() => navigate("ai")} />
            <NavItem label="Build & test" icon="▷" active={view === "build"} onClick={() => navigate("build")} />
            <NavItem label="Advanced" icon="⌘" active={view === "advanced"} onClick={() => navigate("advanced")} />
            <span className="nav-label">Content</span>
            {KIND_ORDER.map((kind) => (
              <NavItem
                key={kind}
                label={KIND_LABELS[kind]}
                icon={ICONS[kind]}
                count={snapshot?.entities[kind]?.length}
                active={view === kind}
                onClick={() => navigate(kind)}
              />
            ))}
          </nav>
          <div className="sidebar-foot">
            <span className="mono">{info ? "v" + info.version : "studio"}</span>
            <span className={"sdk-indicator " + (sdkPath ? "on" : "")}>
              {sdkPath ? "SDK path set" : "SDK not set"}
            </span>
            <span className={"core-indicator " + core.state} title={core.detail}>
              {core.state === "ready"
                ? "Core ready"
                : core.state === "starting"
                  ? core.detail === "not started"
                    ? "Core idle"
                    : "Core starting"
                  : core.state === "error"
                    ? "Core error"
                    : "Core stopped"}
            </span>
          </div>
        </aside>

        <main id="studio-main" className="main" tabIndex={-1}>{renderContent()}</main>
      </div>

      <footer className="statusbar">
        <span>{snapshot ? snapshot.summary.engine.name + " " + snapshot.summary.engine.version : "Ren'Py 8.5.3"}</span>
        <span className={snapshot && snapshot.issues.some((issue) => issue.severity === "error") ? "bad-text" : ""}>
          {snapshot ? snapshot.issues.length + " diagnostics" : "ready"}
        </span>
        <span className="mono grow" title={snapshot?.root}>{snapshot?.root || ""}</span>
        <span className="mono">{info?.python || ""}</span>
        <span className={"core-foot " + core.state}>
          {core.state === "starting" && core.detail === "not started" ? "idle" : core.state}
        </span>
      </footer>

      {showNew && (
        <NewProjectDialog
          onClose={() => setShowNew(false)}
          onCreated={(project) => {
            setShowNew(false);
            adopt(project);
            notify("Project created");
          }}
        />
      )}
      {toast && <div className="toast" role="status" aria-live="polite">{toast}</div>}
    </div>
  );
}

const ICONS: Record<EntityKind, string> = {
  characters: "☺",
  locations: "⌖",
  variables: "𝑥",
  dialogues: "❝",
  scenes: "▦",
  events: "⚡",
  endings: "◉",
  schedules: "◷",
  encounters: "✦",
  actions: "⚒",
  quests: "◆",
  items: "◫",
  clues: "⌕",
  relationships: "∞",
  sprites: "☖",
};

function NavItem({
  label,
  icon,
  count,
  active,
  onClick,
}: {
  label: string;
  icon: string;
  count?: number;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      className={"nav-item" + (active ? " active" : "")}
      aria-current={active ? "page" : undefined}
      onClick={onClick}
    >
      <span className="nav-icon" aria-hidden="true">{icon}</span>
      <span>{label}</span>
      {count !== undefined && <span className="nav-count">{count}</span>}
    </button>
  );
}

function Welcome({
  info,
  openPath,
  setOpenPath,
  onOpen,
  onBrowse,
  onNew,
  busy,
  error,
}: {
  info: AppInfo | null;
  openPath: string;
  setOpenPath: (value: string) => void;
  onOpen: (path: string) => void;
  onBrowse: () => void;
  onNew: () => void;
  busy: boolean;
  error: string | null;
}) {
  return (
    <div className="welcome">
      <div className="welcome-copy">
        <span className="eyebrow">Ren'Py 8.5.3 · external SDK</span>
        <h1>Author a world.<br />Play it as a visual novel.</h1>
        <p>
          A desktop studio for characters, branching dialogue, map travel, schedules, quests, items and
          relationships. Assisted forms and a graph editor share one validated project model with
          generated Ren'Py code.
        </p>
        <div className="welcome-actions">
          <button className="button primary big" onClick={onNew}>Create a project</button>
          <button className="button big" onClick={onBrowse}>Open folder…</button>
        </div>
        <div className="open-row">
          <input
            value={openPath}
            onChange={(event) => setOpenPath(event.target.value)}
            placeholder="D:\\Projects\\My Visual Novel"
            spellCheck={false}
          />
          <button className="button" onClick={() => onOpen(openPath)} disabled={busy || !openPath.trim()}>
            {busy ? "Opening…" : "Open"}
          </button>
        </div>
        {error && <div className="alert error">{error}</div>}
      </div>
      <div className="welcome-side">
        <div className="feature-card">
          <span className="feature-index">01</span>
          <h3>Assisted by default</h3>
          <p>No Ren'Py syntax required. Every field is a validated part of the project model.</p>
        </div>
        <div className="feature-card">
          <span className="feature-index">02</span>
          <h3>Advanced when needed</h3>
          <p>Inspect generated files and custom extensions without making generated code a source of truth.</p>
        </div>
        <div className="feature-card">
          <span className="feature-index">03</span>
          <h3>Verified output</h3>
          <p>Compile, lint and run save, load and rollback tests against your installed 8.5.3 SDK.</p>
        </div>
        <div className="runtime-line">
          <span>Core</span>
          <span className="mono">{info ? "python " + info.python : "starting…"}</span>
        </div>
      </div>
    </div>
  );
}

function NewProjectDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (project: ProjectSnapshot) => void;
}) {
  const [path, setPath] = useState("");
  const [name, setName] = useState("My Open World");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const busyRef = useRef(busy);
  busyRef.current = busy;
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busyRef.current) {
        event.preventDefault();
        closeRef.current();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), a[href]'
      );
      if (!focusable?.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, []);

  const make = async () => {
    setBusy(true);
    setError(null);
    try {
      onCreated(await createProject(path, name));
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-scrim" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="new-project-title" ref={dialogRef}>
        <div className="modal-head">
          <div>
            <span className="eyebrow">New project</span>
            <h2 id="new-project-title">Start an open world</h2>
          </div>
          <button className="button ghost small" onClick={onClose}>Close</button>
        </div>
        <p className="muted">A project is a folder with authored JSON content, custom files and a generated Ren'Py build.</p>
        {error && <div className="alert error">{error}</div>}
        <label>Project name
          <input value={name} onChange={(event) => setName(event.target.value)} autoFocus />
        </label>
        <label>Folder
          <div className="sdk-row">
            <input value={path} onChange={(event) => setPath(event.target.value)} placeholder="Choose an empty folder" />
            <button
              className="button"
              onClick={async () => {
                const folder = await pickFolder("Choose a folder for the new project");
                if (folder) setPath(folder);
              }}
            >
              Browse…
            </button>
          </div>
        </label>
        <p className="muted small-note">The folder must be empty. Starter content is created so the project can build immediately.</p>
        <div className="modal-actions">
          <button className="button" onClick={onClose}>Cancel</button>
          <button className="button primary" onClick={make} disabled={busy || !path.trim() || !name.trim()}>
            {busy ? "Creating…" : "Create project"}
          </button>
        </div>
      </div>
    </div>
  );
}
