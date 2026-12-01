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

type Outcome = {
  label?: string;
  target?: string | null;
  conditions?: any;
};

function outcomesOf(step: ProjectRecord): Outcome[] {
  return Array.isArray(step.outcomes) ? step.outcomes : [];
}

function isUnconditional(outcome: Outcome): boolean {
  return outcome.conditions === null || outcome.conditions === undefined;
}

function reachableSteps(steps: ProjectRecord[]): Set<string> {
  const reached = new Set<string>();
  if (!steps.length) return reached;
  const pending = [0];
  while (pending.length) {
    const index = pending.pop()!;
    if (index < 0 || index >= steps.length || reached.has(steps[index].id)) continue;
    reached.add(steps[index].id);
    const outcomes = outcomesOf(steps[index]);
    let fellThrough = true;
    for (const outcome of outcomes) {
      if (outcome.target) {
        pending.push(steps.findIndex((step) => step.id === outcome.target));
      }
      if (isUnconditional(outcome)) {
        fellThrough = false;
        break;
      }
    }
    if (fellThrough && index + 1 < steps.length) pending.push(index + 1);
  }
  return reached;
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
  const reached = reachableSteps(steps);
  const exits = steps.reduce((total, step) => total + outcomesOf(step).length, 0);
  const endings =
    steps.reduce(
      (total, step) => total + outcomesOf(step).filter((outcome) => !outcome.target).length,
      0
    ) + (steps.length && !outcomesOf(steps[steps.length - 1]).some(isUnconditional) ? 1 : 0);
  const duplicateIds = new Set(
    steps
      .map((step) => step.id)
      .filter((id, index, all) => all.indexOf(id) !== index)
  );

  const commit = (nextSteps: ProjectRecord[]) => onChange({ ...scene, steps: nextSteps });

  const updateStep = (index: number, patch: ProjectRecord) => {
    const oldId = steps[index]?.id;
    let nextSteps = steps.map((step, position) =>
      position === index ? { ...step, ...patch } : { ...step }
    );
    if (patch.id && patch.id !== oldId) {
      nextSteps = nextSteps.map((step) => ({
        ...step,
        outcomes: outcomesOf(step).map((outcome) =>
          outcome.target === oldId ? { ...outcome, target: patch.id } : outcome
        ),
      }));
    }
    commit(nextSteps);
  };

  const move = (index: number, delta: number) => {
    const target = index + delta;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    [next[index], next[target]] = [next[target], next[index]];
    commit(next);
  };

  const remove = (index: number) => {
    const removed = steps[index];
    const referenced = steps.some((step) =>
      outcomesOf(step).some((outcome) => outcome.target === removed.id)
    );
    if (
      referenced &&
      !window.confirm(
        `Step "${removed.id}" is the target of at least one branch exit.\n\n` +
          "Removing it turns those exits into scene endings. Continue?"
      )
    ) {
      return;
    }
    commit(
      steps
        .filter((_, position) => position !== index)
        .map((step) => ({
          ...step,
          outcomes: outcomesOf(step).map((outcome) =>
            outcome.target === removed.id ? { ...outcome, target: null } : outcome
          ),
        }))
    );
  };

  const updateOutcome = (stepIndex: number, outcomeIndex: number, patch: Partial<Outcome>) => {
    const outcomes = outcomesOf(steps[stepIndex]).map((outcome, position) =>
      position === outcomeIndex ? { ...outcome, ...patch } : outcome
    );
    updateStep(stepIndex, { outcomes });
  };

  const moveOutcome = (stepIndex: number, outcomeIndex: number, delta: number) => {
    const outcomes = [...outcomesOf(steps[stepIndex])];
    const target = outcomeIndex + delta;
    if (target < 0 || target >= outcomes.length) return;
    [outcomes[outcomeIndex], outcomes[target]] = [outcomes[target], outcomes[outcomeIndex]];
    updateStep(stepIndex, { outcomes });
  };

  return (
    <div className="scene-timeline">
      <div className="logic-head">
        <span>Timeline</span>
        <span className="muted">
          {steps.length} steps · {exits} branch exits · {endings} scene ending{endings === 1 ? "" : "s"} · conditions gate a step
        </span>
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
                  outcomes: [],
                },
              ],
            })
          }
        >
          Add step
        </button>
      </div>
      <p className="muted logic-empty">
        Branch exits are checked in order after the dialogue. The first match wins. If no exit
        matches, play continues to the next step; the last step ends the scene. Transitions only
        point forward, so loops are rejected.
      </p>
      {!steps.length && <p className="muted logic-empty">A scene needs at least one step.</p>}
      <div className="timeline">
        {steps.map((step, index) => {
          const outcomes = outcomesOf(step);
          const laterSteps = steps.slice(index + 1);
          const unconditionalAt = outcomes.findIndex(isUnconditional);
          const fallback = index + 1 < steps.length ? steps[index + 1].id : null;
          return (
            <div className="timeline-step" key={index}>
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
                  <div className="timeline-actions">
                    <button className="icon-button" type="button" title="Move up" onClick={() => move(index, -1)} disabled={index === 0}>↑</button>
                    <button className="icon-button" type="button" title="Move down" onClick={() => move(index, 1)} disabled={index === steps.length - 1}>↓</button>
                    <button
                      className="icon-button danger-text"
                      type="button"
                      title="Remove step"
                      disabled={steps.length <= 1}
                      onClick={() => remove(index)}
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

                <div className="branch-editor">
                  <div className="branch-head">
                    <div>
                      <strong>Branch exits</strong>
                      <span className="muted">
                        {outcomes.length
                          ? "First matching exit wins"
                          : "No branch exits yet"}
                      </span>
                    </div>
                    <button
                      className="button small"
                      type="button"
                      onClick={() =>
                        updateStep(index, {
                          outcomes: [
                            ...outcomes,
                            {
                              label: index + 1 < steps.length ? "Continue" : "Finish",
                              target: index + 1 < steps.length ? steps[index + 1].id : null,
                              conditions: null,
                            },
                          ],
                        })
                      }
                    >
                      Add exit
                    </button>
                  </div>
                  {!outcomes.length && (
                    <p className="muted branch-empty">
                      No match always continues to {fallback ? <span className="mono">{fallback}</span> : "the scene ending"}.
                    </p>
                  )}
                  {outcomes.map((outcome, outcomeIndex) => {
                    const dead = unconditionalAt >= 0 && outcomeIndex > unconditionalAt;
                    const targetIndex = steps.findIndex((item) => item.id === outcome.target);
                    return (
                      <div className={"branch-row" + (dead ? " branch-dead" : "")} key={outcomeIndex}>
                        <div className="branch-row-top">
                          <span className="branch-index">{outcomeIndex + 1}</span>
                          <label>Label
                            <input
                              value={outcome.label || ""}
                              placeholder="e.g. Trust Mara"
                              onChange={(event) =>
                                updateOutcome(index, outcomeIndex, { label: event.target.value })
                              }
                            />
                          </label>
                          <label>Go to
                            <select
                              value={outcome.target || ""}
                              onChange={(event) =>
                                updateOutcome(index, outcomeIndex, {
                                  target: event.target.value || null,
                                })
                              }
                            >
                              <option value="">End scene</option>
                              {laterSteps.map((candidate) => (
                                <option key={candidate.id} value={candidate.id}>
                                  {candidate.id}
                                </option>
                              ))}
                              {outcome.target && targetIndex <= index && (
                                <option value={outcome.target}>
                                  {outcome.target} (not forward)
                                </option>
                              )}
                            </select>
                          </label>
                          <div className="timeline-actions">
                            <button
                              className="icon-button"
                              type="button"
                              title="Move exit up"
                              disabled={outcomeIndex === 0}
                              onClick={() => moveOutcome(index, outcomeIndex, -1)}
                            >
                              ↑
                            </button>
                            <button
                              className="icon-button"
                              type="button"
                              title="Move exit down"
                              disabled={outcomeIndex === outcomes.length - 1}
                              onClick={() => moveOutcome(index, outcomeIndex, 1)}
                            >
                              ↓
                            </button>
                            <button
                              className="icon-button danger-text"
                              type="button"
                              title="Remove exit"
                              onClick={() =>
                                updateStep(index, {
                                  outcomes: outcomes.filter(
                                    (_, position) => position !== outcomeIndex
                                  ),
                                })
                              }
                            >
                              ×
                            </button>
                          </div>
                        </div>
                        <div className="branch-condition">
                          <LogicEditor
                            mode="conditions"
                            value={outcome.conditions || null}
                            snapshot={snapshot}
                            onChange={(conditions) =>
                              updateOutcome(index, outcomeIndex, { conditions })
                            }
                          />
                        </div>
                        {dead && (
                          <p className="branch-warning">
                            Unreachable: an earlier exit is unconditional.
                          </p>
                        )}
                        {targetIndex <= index && outcome.target && (
                          <p className="branch-warning">
                            Targets must point to a later step; this would create a loop.
                          </p>
                        )}
                        {!outcome.conditions && outcomeIndex === unconditionalAt && outcomeIndex < outcomes.length - 1 && (
                          <p className="branch-warning">
                            Unconditional exit wins, so later exits will never run.
                          </p>
                        )}
                      </div>
                    );
                  })}
                  {outcomes.length > 0 && unconditionalAt < 0 && (
                    <p className="muted branch-empty">
                      No match: continue to {fallback ? <span className="mono">{fallback}</span> : "the scene ending"}.
                    </p>
                  )}
                </div>
                {!reached.has(step.id) && (
                  <p className="branch-warning">
                    Unreachable step: no forward path from the first step reaches this id.
                  </p>
                )}
                {duplicateIds.has(step.id) && (
                  <p className="branch-warning">Duplicate step id. Every step needs a unique id.</p>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
