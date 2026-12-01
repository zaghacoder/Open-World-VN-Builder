import { useState } from "react";
import { invoke, pickFile } from "../api";
import type { ProjectSnapshot } from "../types";

type Preview = {
  ok: boolean;
  path: string;
  language: string;
  lineCount: number;
  translatedCount: number;
  missingCount: number;
  extraCount: number;
  duplicateCount: number;
  changedCount: number;
  missing: Array<{ lineId: string; source: string }>;
  extra: Array<{ lineId: string }>;
  duplicate: string[];
  changed: Array<{ lineId: string; previousSource?: string; currentSource: string; reason: string }>;
  invalid: Array<{ index: number; lineId: string | null; message: string }>;
};

export default function LocalizationPanel({
  snapshot,
  onSnapshot,
}: {
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
}) {
  const [language, setLanguage] = useState("es");
  const [path, setPath] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const previewFile = async (target: string, selectedLanguage?: string) => {
    setBusy("preview");
    setError(null);
    setMessage(null);
    try {
      const result = await invoke<Preview>("localization.preview", {
        path: target,
        ...(selectedLanguage ? { language: selectedLanguage } : {}),
      });
      setPreview(result);
      if (result.language) setLanguage(result.language);
      if (!result.language) {
        setError("This file does not declare a language. Enter one (for example es) and preview again.");
      }
    } catch (caught) {
      setPreview(null);
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const choose = async () => {
    const target = await pickFile("Choose a translated CSV or JSON catalog", [
      { name: "Translation catalog", extensions: ["csv", "json"] },
    ]);
    if (!target) return;
    setPath(target);
    await previewFile(target);
  };

  const apply = async () => {
    if (!preview?.ok || !path) return;
    if (
      !window.confirm(
        "Apply " +
          preview.translatedCount +
          " " +
          language +
          " translation(s)?\n\n" +
          "The existing catalog and project file are backed up first, then validation runs."
      )
    )
      return;
    setBusy("apply");
    setError(null);
    setMessage(null);
    try {
      const result = await invoke<any>("localization.import", { path, language });
      onSnapshot(result.snapshot as ProjectSnapshot);
      await previewFile(path, language);
      setMessage(
        "Applied " +
          preview.translatedCount +
          " line(s) for " +
          language +
          ". " +
          (result.backup ? "Previous catalog backed up." : "Created a new catalog.")
      );
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const exportCatalog = async () => {
    setBusy("export");
    setError(null);
    setMessage(null);
    try {
      const result = await invoke<any>("localization.export", { language });
      setMessage(
        "Exported " +
          result.lineCount +
          " line(s) to " +
          result.csv +
          " and " +
          result.json
      );
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="panel localization-panel">
      <div className="panel-head">
        <div>
          <h2>Localization</h2>
          <span className="muted">Stable line IDs, preview before apply, backup-first imports</span>
        </div>
        <span className="pill">{snapshot.summary.translations?.length || 0} catalog(s)</span>
      </div>
      {snapshot.summary.translations?.length ? (
        <div className="catalog-list">
          {snapshot.summary.translations.map((catalog) => (
            <button
              type="button"
              className={"catalog-chip " + (catalog.language === language ? "active" : "")}
              key={catalog.language}
              onClick={() => {
                setLanguage(catalog.language);
                setPreview(null);
              }}
            >
              {catalog.language} · {catalog.translatedCount}/{catalog.lineCount}
            </button>
          ))}
        </div>
      ) : (
        <p className="muted">No translated catalogs yet. Export a source catalog, translate it, then import it here.</p>
      )}
      <div className="sdk-row">
        <label className="field inline-field">
          <span>Language</span>
          <input
            value={language}
            onChange={(event) => setLanguage(event.target.value)}
            placeholder="es"
            spellCheck={false}
          />
        </label>
        <button className="button" onClick={choose} disabled={Boolean(busy)}>
          {busy === "preview" ? "Reading…" : "Choose translation file…"}
        </button>
        <button className="button" onClick={() => void exportCatalog()} disabled={Boolean(busy)}>
          {busy === "export" ? "Exporting…" : "Export current catalog"}
        </button>
      </div>
      {path && <p className="muted mono small-note">{path}</p>}
      {preview && (
        <div className="translation-preview">
          <div className="preview-counts">
            <span className={preview.ok ? "good-text" : "bad-text"}>
              {preview.ok ? "Ready to apply" : "Fix errors before applying"}
            </span>
            <span>{preview.translatedCount}/{preview.lineCount} translated</span>
            <span>{preview.missingCount} missing</span>
            <span>{preview.extraCount} extra</span>
            <span>{preview.changedCount} source changed</span>
            <span>{preview.duplicateCount} duplicate</span>
          </div>
          {preview.invalid.map((item) => (
            <p className="preview-warning" key={"invalid-" + item.index}>
              Row {item.index}: {item.message}
            </p>
          ))}
          {preview.duplicate.map((lineId) => (
            <p className="preview-warning" key={"duplicate-" + lineId}>
              Duplicate lineId: <code>{lineId}</code>
            </p>
          ))}
          {preview.changed.slice(0, 8).map((item) => (
            <p className="preview-warning" key={"changed-" + item.lineId}>
              Source changed for <code>{item.lineId}</code>: {item.currentSource.slice(0, 80)}
            </p>
          ))}
          {preview.extra.slice(0, 8).map((item) => (
            <p className="preview-warning" key={"extra-" + item.lineId}>
              No authored line matches <code>{item.lineId}</code>; it will be ignored.
            </p>
          ))}
          {preview.missing.slice(0, 8).map((item) => (
            <p className="preview-missing" key={"missing-" + item.lineId}>
              Missing <code>{item.lineId}</code>: {item.source.slice(0, 90)}
            </p>
          ))}
          <div className="button-row">
            <button
              className="button primary"
              onClick={() => void apply()}
              disabled={Boolean(busy) || !preview.ok}
            >
              {busy === "apply" ? "Applying…" : "Apply translation"}
            </button>
            <button
              className="button"
              onClick={() => void previewFile(path || "", language)}
              disabled={Boolean(busy) || !path}
            >
              Preview again
            </button>
          </div>
        </div>
      )}
      {error && <p className="alert error">{error}</p>}
      {message && <p className="alert ok">{message}</p>}
    </section>
  );
}
