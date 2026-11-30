import { useEffect, useMemo, useRef, useState } from "react";
import { invoke, pickFile, reveal } from "../api";
import { useDirtyGuard } from "../unsaved";
import type { AssetRecord, ProjectSnapshot, ThemeRecord } from "../types";
import AssetSelect from "./AssetSelect";

const COLOR_KEYS = [
  ["background", "Background"],
  ["surface", "Surface"],
  ["surfaceAlt", "Surface alt"],
  ["surfaceHover", "Surface hover"],
  ["text", "Text"],
  ["muted", "Muted text"],
  ["accent", "Accent"],
  ["accentText", "Accent text"],
  ["success", "Success"],
  ["danger", "Danger"],
  ["overlay", "Overlay"],
] as const;

const TRANSITIONS = ["none", "fade", "dissolve", "pixellate", "wipeleft", "wiperight", "move"];

function AssetThumb({ asset }: { asset: AssetRecord }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const previewable = asset.kind === "image" || asset.kind === "audio";
  useEffect(() => {
    let active = true;
    setSrc(null);
    setFailed(false);
    if (!previewable) return;
    void (async () => {
      try {
        const result = await invoke<{ dataUrl: string }>("asset.preview", { id: asset.id });
        if (active) setSrc(result.dataUrl);
      } catch {
        if (active) setFailed(true);
      }
    })();
    return () => {
      active = false;
    };
  }, [asset.id, asset.kind, asset.sha256, previewable]);
  if (asset.kind === "audio") {
    if (src) return <audio className="asset-audio" controls preload="none" src={src} />;
    return <div className="asset-thumb asset-thumb-icon">{failed ? "!" : "♪"}</div>;
  }
  if (asset.kind !== "image") {
    return <div className="asset-thumb asset-thumb-icon">Aa</div>;
  }
  if (src) return <img className="asset-thumb" src={src} alt={asset.name} />;
  return <div className="asset-thumb asset-thumb-icon">{failed ? "!" : "…"}</div>;
}

export default function PresentationView({
  snapshot,
  onSnapshot,
  notify,
}: {
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
  notify: (message: string) => void;
}) {
  const [tab, setTab] = useState<"theme" | "assets">("theme");
  const [theme, setTheme] = useState<ThemeRecord>(snapshot.theme);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState("");
  const [assetName, setAssetName] = useState("");
  const [assetTags, setAssetTags] = useState("");
  const [assetDescription, setAssetDescription] = useState("");
  const [importing, setImporting] = useState(false);
  const [filter, setFilter] = useState("all");
  const themeRoot = useRef(snapshot.root);

  useEffect(() => {
    const rootChanged = themeRoot.current !== snapshot.root;
    themeRoot.current = snapshot.root;
    // An asset import replaces the snapshot but must not discard theme edits.
    setTheme((current) =>
      rootChanged || JSON.stringify(current) === JSON.stringify(snapshot.theme)
        ? snapshot.theme
        : current
    );
  }, [snapshot.root, snapshot.theme]);

  const dirty = useMemo(
    () => JSON.stringify(theme) !== JSON.stringify(snapshot.theme),
    [theme, snapshot.theme]
  );
  useDirtyGuard("presentation-theme", dirty);

  const setGroup = (
    group: "colors" | "typography" | "motion" | "audio" | "accessibility",
    key: string,
    value: unknown
  ) =>
    setTheme((current) => ({
      ...current,
      [group]: { ...(current[group] as Record<string, unknown>), [key]: value },
    }));

  const saveTheme = async () => {
    setSaving(true);
    setError(null);
    try {
      const next = await invoke<ProjectSnapshot>("theme.save", { theme });
      onSnapshot(next);
      notify("Theme saved");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const browseAsset = async () => {
    const picked = await pickFile("Import a presentation asset", [
      { name: "Presentation assets", extensions: ["png", "jpg", "jpeg", "webp", "gif", "ogg", "opus", "mp3", "wav", "ttf", "otf"] },
      { name: "All files", extensions: ["*"] },
    ]);
    if (!picked) return;
    setSource(picked);
    if (!assetName) {
      const base = picked.replace(/\\/g, "/").split("/").pop() || "Asset";
      setAssetName(base.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
    }
  };

  const importAsset = async () => {
    if (!source) {
      setError("Choose a file to import.");
      return;
    }
    setImporting(true);
    setError(null);
    try {
      const result = await invoke<{ snapshot: ProjectSnapshot }>("asset.import", {
        source,
        name: assetName || undefined,
        description: assetDescription,
        tags: assetTags.split(",").map((tag) => tag.trim()).filter(Boolean),
      });
      onSnapshot(result.snapshot);
      setSource("");
      setAssetName("");
      setAssetTags("");
      setAssetDescription("");
      notify("Asset imported");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setImporting(false);
    }
  };

  const removeAsset = async (asset: AssetRecord) => {
    if (!window.confirm(`Remove ${asset.name}? Deletion is blocked while authored content still references it.`)) return;
    setError(null);
    try {
      const result = await invoke<{ snapshot: ProjectSnapshot }>("asset.delete", { id: asset.id });
      onSnapshot(result.snapshot);
      notify("Asset removed");
    } catch (caught) {
      setError((caught as Error).message);
    }
  };

  const assets = snapshot.assets.assets.filter(
    (asset) => filter === "all" || asset.kind === filter
  );

  return (
    <div className="presentation-view">
      <div className="page-head">
        <div>
          <p className="eyebrow">Stage 5 · presentation</p>
          <h1>Look, sound, and feel</h1>
          <p className="muted">Theme tokens drive every generated screen. Assets are copied into the project and verified by hash.</p>
        </div>
        <div className="head-actions">
          <button className={"button " + (tab === "theme" ? "primary" : "")} type="button" onClick={() => setTab("theme")}>Theme</button>
          <button className={"button " + (tab === "assets" ? "primary" : "")} type="button" onClick={() => setTab("assets")}>
            Assets <span className="nav-count">{snapshot.assets.assets.length}</span>
          </button>
        </div>
      </div>

      {error && <div className="banner error"><strong>Presentation error</strong><span>{error}</span></div>}

      {tab === "theme" && (
        <div className="presentation-grid">
          <section className="panel">
            <div className="panel-head">
              <div>
                <p className="eyebrow">Identity</p>
                <h2>{theme.name}</h2>
              </div>
              <div className="head-actions">
                <button className="button" type="button" disabled={!dirty || saving} onClick={() => setTheme(snapshot.theme)}>Reset</button>
                <button className="button primary" type="button" disabled={!dirty || saving} onClick={() => void saveTheme()}>
                  {saving ? "Saving…" : "Save theme"}
                </button>
              </div>
            </div>
            <div className="form-grid">
              <label>Theme name
                <input value={theme.name} onChange={(event) => setTheme({ ...theme, name: event.target.value })} />
              </label>
              <label>Menu background
                <AssetSelect
                  value={theme.menuBackground}
                  kind="image"
                  snapshot={snapshot}
                  onChange={(value) => setTheme({ ...theme, menuBackground: value })}
                />
                <small>Registered image inside assets/. Leave blank for the solid theme background.</small>
              </label>
            </div>
            <div className="token-grid">
              {COLOR_KEYS.map(([key, label]) => (
                <label className="color-token" key={key}>
                  <span>{label}</span>
                  <span className="color-row">
                    <input
                      type="color"
                      value={(theme.colors[key] || "#000000").slice(0, 7)}
                      onChange={(event) => setGroup("colors", key, event.target.value)}
                    />
                    <input
                      className="mono"
                      value={theme.colors[key] || ""}
                      onChange={(event) => setGroup("colors", key, event.target.value)}
                    />
                  </span>
                </label>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div>
                <p className="eyebrow">Typography</p>
                <h2>Legible by default</h2>
              </div>
            </div>
            <div className="form-grid">
              <label>Font asset
                <AssetSelect
                  value={theme.typography.font}
                  kind="font"
                  snapshot={snapshot}
                  onChange={(value) => setGroup("typography", "font", value)}
                />
                <small>Leave blank to use DejaVuSans. Invalid files are reported by lint.</small>
              </label>
              <label>Base body size
                <input type="number" min={16} max={72} value={theme.typography.bodySize ?? 28}
                  onChange={(event) => setGroup("typography", "bodySize", Number(event.target.value))} />
              </label>
              <label>Speaker name size
                <input type="number" min={16} max={96} value={theme.typography.nameSize ?? 34}
                  onChange={(event) => setGroup("typography", "nameSize", Number(event.target.value))} />
              </label>
              <label>Heading size
                <input type="number" min={18} max={120} value={theme.typography.headingSize ?? 40}
                  onChange={(event) => setGroup("typography", "headingSize", Number(event.target.value))} />
              </label>
              <label>Small text size
                <input type="number" min={12} max={48} value={theme.typography.smallSize ?? 18}
                  onChange={(event) => setGroup("typography", "smallSize", Number(event.target.value))} />
              </label>
              <label>Line spacing
                <input type="number" step="0.05" min={1} max={3} value={theme.typography.lineSpacing ?? 1.35}
                  onChange={(event) => setGroup("typography", "lineSpacing", Number(event.target.value))} />
              </label>
            </div>
          </section>

          <section className="panel">
            <div className="panel-head"><div><p className="eyebrow">Motion</p><h2>Transitions</h2></div></div>
            <div className="form-grid">
              <label>Scene opening
                <select value={theme.motion.sceneTransition || "fade"} onChange={(event) => setGroup("motion", "sceneTransition", event.target.value)}>
                  {TRANSITIONS.map((value) => <option key={value} value={value}>{value}</option>)}
                </select>
              </label>
              <label>Dialogue
                <select value={theme.motion.dialogueTransition || "dissolve"} onChange={(event) => setGroup("motion", "dialogueTransition", event.target.value)}>
                  {TRANSITIONS.map((value) => <option key={value} value={value}>{value}</option>)}
                </select>
              </label>
              <label>Menus
                <select value={theme.motion.menuTransition || "dissolve"} onChange={(event) => setGroup("motion", "menuTransition", event.target.value)}>
                  {TRANSITIONS.map((value) => <option key={value} value={value}>{value}</option>)}
                </select>
              </label>
              <label>Duration (seconds)
                <input type="number" step="0.05" min={0} max={3} value={theme.motion.transitionDuration ?? 0.35}
                  onChange={(event) => setGroup("motion", "transitionDuration", Number(event.target.value))} />
              </label>
            </div>
          </section>

          <section className="panel">
            <div className="panel-head"><div><p className="eyebrow">Audio</p><h2>Mix defaults</h2></div></div>
            <div className="form-grid">
              {[["musicVolume", "Music"], ["sfxVolume", "Sound effects"], ["voiceVolume", "Voice"]].map(([key, label]) => (
                <label key={key}>{label} · {Math.round(Number(theme.audio[key] ?? 0) * 100)}%
                  <input type="range" min={0} max={1} step="0.05" value={theme.audio[key] ?? 0}
                    onChange={(event) => setGroup("audio", key, Number(event.target.value))} />
                </label>
              ))}
              <label>Fade seconds
                <input type="number" step="0.1" min={0} max={10} value={theme.audio.fadeSeconds ?? 1}
                  onChange={(event) => setGroup("audio", "fadeSeconds", Number(event.target.value))} />
              </label>
            </div>
          </section>

          <section className="panel span-2">
            <div className="panel-head"><div><p className="eyebrow">Accessibility</p><h2>Player controls</h2></div></div>
            <div className="form-grid">
              <label className="inline-check">
                <input type="checkbox" checked={theme.accessibility.allowHighContrast ?? true}
                  onChange={(event) => setGroup("accessibility", "allowHighContrast", event.target.checked)} />
                Allow high contrast
              </label>
              <label className="inline-check">
                <input type="checkbox" checked={theme.accessibility.defaultHighContrast ?? false}
                  onChange={(event) => setGroup("accessibility", "defaultHighContrast", event.target.checked)} />
                Start in high contrast
              </label>
              <label className="inline-check">
                <input type="checkbox" checked={theme.accessibility.allowReducedMotion ?? true}
                  onChange={(event) => setGroup("accessibility", "allowReducedMotion", event.target.checked)} />
                Allow reduced motion
              </label>
              <label className="inline-check">
                <input type="checkbox" checked={theme.accessibility.defaultReducedMotion ?? false}
                  onChange={(event) => setGroup("accessibility", "defaultReducedMotion", event.target.checked)} />
                Start with reduced motion
              </label>
              <label className="span-2">Content notes
                <textarea rows={3} value={theme.accessibility.contentNotes || ""}
                  onChange={(event) => setGroup("accessibility", "contentNotes", event.target.value)} />
                <small>Shown from the in-game accessibility screen.</small>
              </label>
            </div>
          </section>
        </div>
      )}

      {tab === "assets" && (
        <div className="asset-layout">
          <section className="panel">
            <div className="panel-head"><div><p className="eyebrow">Import</p><h2>Add an asset</h2></div></div>
            <div className="form-grid">
              <label className="span-2">Source file
                <span className="sdk-row">
                  <input value={source} readOnly placeholder="No file selected" />
                  <button className="button" type="button" onClick={() => void browseAsset()}>Browse…</button>
                </span>
              </label>
              <label>Display name
                <input value={assetName} onChange={(event) => setAssetName(event.target.value)} placeholder="Harbor at dusk" />
              </label>
              <label>Tags
                <input value={assetTags} onChange={(event) => setAssetTags(event.target.value)} placeholder="background, harbor" />
              </label>
              <label className="span-2">Description
                <textarea rows={2} value={assetDescription} onChange={(event) => setAssetDescription(event.target.value)} />
              </label>
            </div>
            <div className="head-actions">
              <button className="button primary" type="button" disabled={importing || !source} onClick={() => void importAsset()}>
                {importing ? "Importing…" : "Import asset"}
              </button>
            </div>
            <p className="muted small-note">Images, audio, and fonts are copied into assets/ with a SHA-256 fingerprint. Re-importing a changed file creates a new asset record.</p>
          </section>

          <section className="panel">
            <div className="panel-head">
              <div><p className="eyebrow">Registry</p><h2>{snapshot.assets.assets.length} assets</h2></div>
              <select value={filter} onChange={(event) => setFilter(event.target.value)}>
                <option value="all">All kinds</option>
                <option value="image">Images</option>
                <option value="audio">Audio</option>
                <option value="font">Fonts</option>
                <option value="other">Other</option>
              </select>
            </div>
            {!assets.length && <p className="muted logic-empty">No assets yet. Import a background, music cue, or font to begin.</p>}
            <div className="asset-grid">
              {assets.map((asset) => (
                <article className="asset-card" key={asset.id}>
                  <AssetThumb asset={asset} />
                  <div className="asset-body">
                    <strong>{asset.name}</strong>
                    <span className="mono asset-path">{asset.path}</span>
                    <span className="muted">{asset.kind}{asset.width ? ` · ${asset.width}×${asset.height}` : ""} · {(asset.size / 1024).toFixed(1)} KB</span>
                    {asset.tags.length > 0 && <span className="tag-row">{asset.tags.map((tag) => <span className="tag" key={tag}>{tag}</span>)}</span>}
                    <span className="asset-actions">
                      <button className="button small" type="button" onClick={() => reveal(`${snapshot.root}/assets/${asset.path}`)}>Reveal</button>
                      <button className="button small danger-text" type="button" onClick={() => void removeAsset(asset)}>Remove</button>
                    </span>
                  </div>
                </article>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}