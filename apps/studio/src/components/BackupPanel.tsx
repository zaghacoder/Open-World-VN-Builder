import { useEffect, useState } from "react";
import { invoke } from "../api";
import type { ProjectSnapshot } from "../types";

type Backup = {
  name: string;
  reason: string;
  created: string;
  files: string[];
  size: number;
};

type PreviewFile = {
  path: string;
  size: number;
  exists: boolean;
  changed: boolean;
  action: "create" | "update" | "unchanged";
};

type Preview = {
  backup: string;
  files: PreviewFile[];
  creates: number;
  updates: number;
  unchanged: number;
};

function formatBytes(value: number): string {
  if (value < 1024) return value + " B";
  if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KB";
  return (value / (1024 * 1024)).toFixed(1) + " MB";
}

export default function BackupPanel({
  snapshot,
  onSnapshot,
}: {
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
}) {
  const [backups, setBackups] = useState<Backup[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [previews, setPreviews] = useState<Record<string, Preview>>({});
  const [previewing, setPreviewing] = useState<string | null>(null);

  const load = async () => {
    setError(null);
    try {
      const result = await invoke<{ backups: Backup[] }>("backup.list");
      setBackups(result.backups);
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  useEffect(() => {
    setPreviews({});
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot.root]);

  const preview = async (backup: Backup) => {
    setPreviewing(backup.name);
    setError(null);
    try {
      const result = await invoke<Preview>("backup.preview", { name: backup.name });
      setPreviews((current) => ({ ...current, [backup.name]: result }));
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setPreviewing(null);
    }
  };

  const restore = async (backup: Backup) => {
    if (!window.confirm(`Restore ${backup.files.length} file(s) from ${backup.reason}? A recovery snapshot of the current project is created first.`)) {
      return;
    }
    setBusy(backup.name);
    setError(null);
    setNotice("");
    try {
      const result = await invoke<{ snapshot: ProjectSnapshot; restored: string[]; recoverySnapshot: string }>(
        "backup.restore",
        { name: backup.name }
      );
      onSnapshot(result.snapshot);
      setNotice(`Restored ${result.restored.length} file(s). Recovery snapshot: ${result.recoverySnapshot}`);
      setPreviews({});
      await load();
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="panel span-2">
      <div className="panel-head">
        <div>
          <h2>Backups &amp; recovery</h2>
          <span className="muted">Every authored write keeps the previous file. Restores are validated and rolled back on failure.</span>
        </div>
        <button className="button small" type="button" onClick={() => void load()} disabled={Boolean(busy)}>Refresh</button>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert ok">{notice}</div>}
      {!backups.length ? (
        <p className="muted">No backups yet. Saving a character, scene, theme, or asset creates one.</p>
      ) : (
        <div className="backup-list">
          {backups.slice(0, 20).map((backup) => (
            <details className="backup-item" key={backup.name}>
              <summary>
                <strong>{backup.reason}</strong>
                <span className="muted">{new Date(backup.created).toLocaleString()} · {backup.files.length} files · {formatBytes(backup.size)}</span>
                <button
                  className="button small"
                  type="button"
                  disabled={Boolean(busy)}
                  onClick={(event) => {
                    event.preventDefault();
                    void restore(backup);
                  }}
                >
                  {busy === backup.name ? "Restoring…" : "Restore"}
                </button>
              </summary>
              <div className="backup-files">
                {backup.files.map((file) => <span className="mono" key={file}>{file}</span>)}
              </div>
              <div className="backup-preview">
                <button
                  className="button small"
                  type="button"
                  disabled={Boolean(busy) || Boolean(previewing)}
                  onClick={() => void preview(backup)}
                >
                  {previewing === backup.name ? "Comparing…" : "Preview changes"}
                </button>
                {previews[backup.name] && (
                  <div className="backup-preview-result">
                    <span className="muted">
                      {previews[backup.name].creates} create · {previews[backup.name].updates} update ·{" "}
                      {previews[backup.name].unchanged} unchanged
                    </span>
                    {previews[backup.name].files.map((file) => (
                      <span className={"backup-change " + file.action} key={file.path}>
                        <b>{file.action}</b> {file.path}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}
