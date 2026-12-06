import { useEffect, useState } from "react";
import { invoke } from "../api";
import {
  KIND_LABELS,
  KIND_ORDER,
  type ProjectSnapshot,
} from "../types";

export default function Overview({
  snapshot,
  onSnapshot,
  go,
  notify,
  sdkPath,
}: {
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
  go: (view: any) => void;
  notify: (message: string) => void;
  sdkPath: string;
}) {
  const [name, setName] = useState(snapshot.project.name);
  const [startDialogue, setStartDialogue] = useState(snapshot.project.startDialogue);
  const [startScene, setStartScene] = useState(snapshot.project.startScene || "");
  const [startLocation, setStartLocation] = useState(snapshot.project.startLocation || "");
  const [startingMoney, setStartingMoney] = useState(Number(snapshot.project.settings?.startingMoney || 0));
  const [clockDay, setClockDay] = useState(Number(snapshot.project.settings?.clock?.startDay || 1));
  const [clockWeekday, setClockWeekday] = useState(snapshot.project.settings?.clock?.startWeekday || "monday");
  const [clockTime, setClockTime] = useState(() => {
    const minute = Number(snapshot.project.settings?.clock?.startMinute ?? 480);
    return String(Math.floor(minute / 60)).padStart(2, "0") + ":" + String(minute % 60).padStart(2, "0");
  });
  const [dayCycleEnabled, setDayCycleEnabled] = useState(Boolean(snapshot.project.settings?.dayCycle?.enabled));
  const [wakeTime, setWakeTime] = useState(() => {
    const minute = Number(snapshot.project.settings?.dayCycle?.wakeMinute ?? 420);
    return String(Math.floor(minute / 60)).padStart(2, "0") + ":" + String(minute % 60).padStart(2, "0");
  });
  const [maxDay, setMaxDay] = useState(
    snapshot.project.settings?.dayCycle?.maxDay === null ||
      snapshot.project.settings?.dayCycle?.maxDay === undefined
      ? ""
      : String(snapshot.project.settings.dayCycle.maxDay)
  );
  const [developer, setDeveloper] = useState(Boolean(snapshot.project.settings?.developer));
  const [width, setWidth] = useState(Number(snapshot.project.settings?.resolution?.width || 1920));
  const [height, setHeight] = useState(Number(snapshot.project.settings?.resolution?.height || 1080));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setName(snapshot.project.name);
    setStartDialogue(snapshot.project.startDialogue);
    setStartScene(snapshot.project.startScene || "");
    setStartLocation(snapshot.project.startLocation || "");
    setStartingMoney(Number(snapshot.project.settings?.startingMoney || 0));
    setClockDay(Number(snapshot.project.settings?.clock?.startDay || 1));
    setClockWeekday(snapshot.project.settings?.clock?.startWeekday || "monday");
    const minute = Number(snapshot.project.settings?.clock?.startMinute ?? 480);
    setClockTime(
      String(Math.floor(minute / 60)).padStart(2, "0") + ":" + String(minute % 60).padStart(2, "0")
    );
    setDayCycleEnabled(Boolean(snapshot.project.settings?.dayCycle?.enabled));
    const wakeMinute = Number(snapshot.project.settings?.dayCycle?.wakeMinute ?? 420);
    setWakeTime(
      String(Math.floor(wakeMinute / 60)).padStart(2, "0") + ":" + String(wakeMinute % 60).padStart(2, "0")
    );
    setMaxDay(
      snapshot.project.settings?.dayCycle?.maxDay === null ||
        snapshot.project.settings?.dayCycle?.maxDay === undefined
        ? ""
        : String(snapshot.project.settings.dayCycle.maxDay)
    );
    setDeveloper(Boolean(snapshot.project.settings?.developer));
    setWidth(Number(snapshot.project.settings?.resolution?.width || 1920));
    setHeight(Number(snapshot.project.settings?.resolution?.height || 1080));
  }, [snapshot.project]);

  const saveSettings = async () => {
    setSaving(true);
    setError(null);
    try {
      const [hours, minutes] = clockTime.split(":").map(Number);
      if (!Number.isFinite(hours) || !Number.isFinite(minutes)) {
        throw new Error("Clock start must be HH:MM.");
      }
      const [wakeHours, wakeMinutes] = wakeTime.split(":").map(Number);
      if (!Number.isFinite(wakeHours) || !Number.isFinite(wakeMinutes)) {
        throw new Error("Wake time must be HH:MM.");
      }
      const parsedMaxDay = maxDay.trim() === "" ? null : Number(maxDay);
      if (parsedMaxDay !== null && (!Number.isFinite(parsedMaxDay) || parsedMaxDay < 1)) {
        throw new Error("Max day must be a positive whole number, or blank for no limit.");
      }
      const next = await invoke<ProjectSnapshot>("project.update", {
        project: {
          name,
          startDialogue,
          startScene: startScene || null,
          startLocation: startLocation || null,
          settings: {
            ...(snapshot.project.settings || {}),
            clock: {
              ...(snapshot.project.settings?.clock || {}),
              startDay: clockDay,
              startWeekday: clockWeekday,
              startMinute: hours * 60 + minutes,
            },
            startingMoney,
            dayCycle: {
              ...(snapshot.project.settings?.dayCycle || {}),
              enabled: dayCycleEnabled,
              wakeMinute: wakeHours * 60 + wakeMinutes,
              maxDay: parsedMaxDay === null ? null : Math.floor(parsedMaxDay),
            },
            developer,
            resolution: { width, height },
          },
        },
      });
      onSnapshot(next);
      notify("Project settings saved");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const errors = snapshot.issues.filter((issue) => issue.severity === "error");
  const warnings = snapshot.issues.filter((issue) => issue.severity === "warning");

  return (
    <div className="overview">
      <div className="page-head">
        <div>
          <span className="eyebrow">Project overview</span>
          <h1>{snapshot.project.name}</h1>
          <p className="muted mono">{snapshot.root}</p>
        </div>
        <div className="status-cluster">
          <div className={"status-dot " + (errors.length ? "bad" : "good")} />
          <div>
            <strong>{errors.length ? errors.length + " errors" : "Content valid"}</strong>
            <span className="muted">{warnings.length} warnings · content v{snapshot.project.contentVersion}</span>
          </div>
        </div>
      </div>

      <section className="metric-grid">
        {KIND_ORDER.map((kind) => (
          <button key={kind} className="metric" onClick={() => go(kind)}>
            <span>{KIND_LABELS[kind]}</span>
            <strong>{snapshot.entities[kind]?.length || 0}</strong>
          </button>
        ))}
      </section>

      <div className="overview-grid">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Stage 4 world simulation</h2>
              <span className="muted">Map travel, clock, schedules, encounters and economy</span>
            </div>
            <span className="pill">world pass</span>
          </div>
          <div className="checklist">
            <div><span className="check">✓</span> Connected map locations with travel time</div>
            <div><span className="check">✓</span> Calendar clock, money and starting location</div>
            <div><span className="check">✓</span> Character schedules and NPC presence</div>
            <div><span className="check">✓</span> Once-only and cooldown encounters</div>
            <div><span className="check">✓</span> Quest journal, inventory and relationship dimensions</div>
            <div><span className="check">✓</span> Runtime world HUD and generated world tests</div>
          </div>
          <div className="button-row">
            <button className="button primary" onClick={() => go("build")}>Build &amp; test</button>
            <button className="button" onClick={() => go("scenes")}>Open scene timeline</button>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Stage 5 presentation</h2>
              <span className="muted">Theme tokens, sprites, audio, transitions and access</span>
            </div>
            <span className="pill">{snapshot.summary.themeName || snapshot.theme.name}</span>
          </div>
          <div className="checklist">
            <div><span className="check">✓</span> {Object.keys(snapshot.theme.colors || {}).length} theme colour tokens</div>
            <div><span className="check">✓</span> {snapshot.assets.assets.length} registered assets · {snapshot.assets.assets.filter((asset) => asset.kind === "image").length} images · {snapshot.assets.assets.filter((asset) => asset.kind === "audio").length} audio</div>
            <div><span className="check">✓</span> {snapshot.entities.sprites?.length || 0} layered sprites</div>
            <div><span className="check">✓</span> Text scale {snapshot.theme.typography.defaultScale ?? 1}× · reduced motion {snapshot.theme.accessibility.allowReducedMotion ? "available" : "off"}</div>
            <div><span className="check">✓</span> Authored content notes for the accessibility screen</div>
          </div>
          <div className="button-row">
            <button className="button primary" onClick={() => go("presentation")}>Open presentation</button>
            <button className="button" onClick={() => go("sprites")}>Manage sprites</button>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Stage 13 gameplay kernel</h2>
              <span className="muted">Actions, costs, day cycle and evidence</span>
            </div>
            <span className="pill">{snapshot.entities.actions?.length || 0} actions</span>
          </div>
          <div className="checklist">
            <div><span className="check">✓</span> {snapshot.entities.actions?.length || 0} declarative actions with costs, conditions and effects</div>
            <div><span className="check">✓</span> {snapshot.entities.clues?.length || 0} evidence clues · {snapshot.entities.clues?.filter((clue) => clue.initial).length || 0} start discovered</div>
            <div><span className="check">✓</span> Day cycle {snapshot.project.settings?.dayCycle?.enabled ? "enabled" : "disabled"} · wake {String(Math.floor(Number(snapshot.project.settings?.dayCycle?.wakeMinute ?? 420) / 60)).padStart(2, "0")}:{String(Number(snapshot.project.settings?.dayCycle?.wakeMinute ?? 420) % 60).padStart(2, "0")}</div>
            <div><span className="check">✓</span> Atomic action rollback, once/per-day/cooldown policies and generated tests</div>
          </div>
          <div className="button-row">
            <button className="button primary" onClick={() => go("actions")}>Open actions</button>
            <button className="button" onClick={() => go("clues")}>Open evidence</button>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Diagnostics</h2>
              <span className="muted">Refs, bounds, graph and reachability</span>
            </div>
          </div>
          {snapshot.issues.length === 0 ? (
            <p className="ok-box">No validation issues. The authored bundle is clean.</p>
          ) : (
            <div className="issue-list">
              {snapshot.issues.slice(0, 12).map((issue, index) => (
                <div key={index} className={"issue " + issue.severity}>
                  <span className="issue-code">{issue.code}</span>
                  <span>{issue.message}</span>
                  <span className="issue-path">{issue.path}</span>
                </div>
              ))}
            </div>
          )}
          {snapshot.issues.length > 12 && <p className="muted">+{snapshot.issues.length - 12} more</p>}
        </section>

        <section className="panel span-2">
          <div className="panel-head">
            <div>
              <h2>Project settings</h2>
              <span className="muted">The core writes project.json atomically</span>
            </div>
            {sdkPath ? <span className="pill good">SDK configured</span> : <span className="pill">SDK not set</span>}
          </div>
          {error && <div className="alert error">{error}</div>}
          <div className="form-grid">
            <label>Project name
              <input value={name} onChange={(event) => setName(event.target.value)} />
            </label>
            <label>Start scene
              <select value={startScene} onChange={(event) => setStartScene(event.target.value)}>
                <option value="">Direct dialogue (no scene)</option>
                {(snapshot.entities.scenes || []).map((scene) => (
                  <option key={scene.id} value={scene.id}>{scene.name} ({scene.id})</option>
                ))}
              </select>
              <small>When set, the scene timeline starts the story.</small>
            </label>
            <label>Fallback start dialogue
              <select value={startDialogue} onChange={(event) => setStartDialogue(event.target.value)}>
                {(snapshot.entities.dialogues || []).map((dialogue) => (
                  <option key={dialogue.id} value={dialogue.id}>{dialogue.name} ({dialogue.id})</option>
                ))}
              </select>
            </label>
            <label>Starting location
              <select value={startLocation} onChange={(event) => setStartLocation(event.target.value)}>
                <option value="">First authored location</option>
                {(snapshot.entities.locations || []).map((location) => (
                  <option key={location.id} value={location.id}>{location.name} ({location.id})</option>
                ))}
              </select>
            </label>
            <label>Starting money
              <input type="number" min="0" value={startingMoney} onChange={(event) => setStartingMoney(Number(event.target.value))} />
            </label>
            <label className="check-row">
              <input type="checkbox" checked={dayCycleEnabled} onChange={(event) => setDayCycleEnabled(event.target.checked)} />
              <span>Enable day cycle</span>
            </label>
            <label>Wake time
              <input type="time" value={wakeTime} onChange={(event) => setWakeTime(event.target.value)} />
              <small>Sleeping advances to this time on the next day.</small>
            </label>
            <label>Final day
              <input
                type="number"
                min="1"
                placeholder="No limit"
                value={maxDay}
                onChange={(event) => setMaxDay(event.target.value)}
              />
              <small>Blank means unlimited; sleeping past it is refused.</small>
            </label>
            <label>Clock start day
              <input type="number" min="1" value={clockDay} onChange={(event) => setClockDay(Number(event.target.value))} />
            </label>
            <label>Clock start weekday
              <select value={clockWeekday} onChange={(event) => setClockWeekday(event.target.value)}>
                {["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].map((day) => (
                  <option key={day} value={day}>{day}</option>
                ))}
              </select>
            </label>
            <label>Clock start time
              <input type="time" value={clockTime} onChange={(event) => setClockTime(event.target.value)} />
            </label>
            <label>Width
              <input type="number" value={width} onChange={(event) => setWidth(Number(event.target.value))} />
            </label>
            <label>Height
              <input type="number" value={height} onChange={(event) => setHeight(Number(event.target.value))} />
            </label>
            <label className="check-row">
              <input type="checkbox" checked={developer} onChange={(event) => setDeveloper(event.target.checked)} />
              <span>Developer mode</span>
            </label>
            <div className="button-row align-end">
              <button className="button primary" onClick={saveSettings} disabled={saving}>
                {saving ? "Saving…" : "Save settings"}
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
