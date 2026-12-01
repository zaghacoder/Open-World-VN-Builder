import type { ProjectRecord, ProjectSnapshot } from "../types";
import LogicEditor from "./LogicEditor";

function nextStepId(steps: ProjectRecord[]): string {
  const used = new Set(steps.map((step) => step.id));
  for (let index = steps.length + 1; index < steps.length + 1000; index += 1) {
    const candidate = "step" + index;
    if (!used.has(candidate)) return candidate;
  }
  return "step_" + Date.now();
}

export default function SceneTimeline({
  scene,
  snapshot,
  onChange,
}: {
  scene: ProjectRecord;
  snapshot: ProjectSnapshot;
  onChange: (scene: ProjectRecord) => void;
}) {
  const steps: ProjectRecord[] = scene.steps || [];
  const dialogues = snapshot.entities.dialogues || [];

  const updateStep = (index: number, patch: ProjectRecord) =>
    onChange({
      ...scene,
      steps: steps.map((step, position) => (position === index ? { ...step, ...patch } : step)),
    });

  const move = (index: number, delta: number) => {
    const target = index + delta;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    [next[index], next[target]] = [next[target], next[index]];
    onChange({ ...scene, steps: next });
  };

  return (
    <div className="scene-timeline">
      <div className="logic-head">
        <span>Timeline</span>
        <span className="muted">{steps.length} steps · play in order · conditions gate a step</span>
        <button
          className="button small"
          type="button"
          disabled={!dialogues.length}
          title={!dialogues.length ? "Create a dialogue before adding scene steps" : "Add step"}
          onClick={() =>
            onChange({
              ...scene,
              steps: [
                ...steps,
                {
                  id: nextStepId(steps),
                  dialogue: dialogues[0]?.id || "",
                  note: "",
                  transition: "none",
                  conditions: null,
                  effects: [],
                },
              ],
            })
          }
        >
          Add step
        </button>
      </div>
      {!steps.length && <p className="muted logic-empty">A scene needs at least one step.</p>}
      <div className="timeline">
        {steps.map((step, index) => (
          <div className="timeline-step" key={step.id || index}>
            <div className="timeline-marker">{index + 1}</div>
            <div className="timeline-body">
              <div className="timeline-top">
                <label>Step ID
                  <input
                    value={step.id || ""}
                    onChange={(event) => updateStep(index, { id: event.target.value })}
                  />
                </label>
                <label>Dialogue
                  <select
                    value={step.dialogue || ""}
                    onChange={(event) => updateStep(index, { dialogue: event.target.value })}
                  >
                    <option value="">Select dialogue</option>
                    {dialogues.map((dialogue) => (
                      <option key={dialogue.id} value={dialogue.id}>{dialogue.name} ({dialogue.id})</option>
                    ))}
                  </select>
                </label>
                <label>Transition
                  <select
                    value={step.transition || "none"}
                    onChange={(event) =>
                      updateStep(index, {
                        transition: event.target.value === "none" ? null : event.target.value,
                      })
                    }
                  >
                    {["none", "fade", "dissolve", "pixellate", "wipeleft", "wiperight", "move"].map(
                      (value) => <option key={value} value={value}>{value}</option>
                    )}
                  </select>
                </label>
                <div className="timeline-actions">
                  <button className="icon-button" type="button" title="Move up" onClick={() => move(index, -1)} disabled={index === 0}>↑</button>
                  <button className="icon-button" type="button" title="Move down" onClick={() => move(index, 1)} disabled={index === steps.length - 1}>↓</button>
                  <button
                    className="icon-button danger-text"
                    type="button"
                    title="Remove step"
                    disabled={steps.length <= 1}
                    onClick={() => onChange({ ...scene, steps: steps.filter((_, position) => position !== index) })}
                  >
                    ×
                  </button>
                </div>
              </div>
              <label className="timeline-note">Note
                <input
                  value={step.note || ""}
                  placeholder="Optional direction for this beat"
                  onChange={(event) => updateStep(index, { note: event.target.value })}
                />
              </label>
              <div className="timeline-logic">
                <LogicEditor
                  mode="conditions"
                  value={step.conditions || null}
                  snapshot={snapshot}
                  onChange={(conditions) => updateStep(index, { conditions })}
                />
                <LogicEditor
                  mode="effects"
                  value={step.effects || []}
                  snapshot={snapshot}
                  onChange={(effects) => updateStep(index, { effects })}
                />
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
