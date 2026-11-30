import type { ProjectRecord, ProjectSnapshot } from "../types";
import AssetSelect from "./AssetSelect";

const CONDITION_TYPES = [
  { value: "variable", label: "Variable" },
  { value: "quest", label: "Quest stage" },
  { value: "item", label: "Item count" },
  { value: "relationship", label: "Relationship" },
  { value: "time", label: "Time" },
  { value: "money", label: "Money" },
];

const EFFECT_TYPES = [
  { value: "set_variable", label: "Set variable" },
  { value: "add_variable", label: "Add to variable" },
  { value: "set_quest_stage", label: "Set quest stage" },
  { value: "give_item", label: "Give item" },
  { value: "remove_item", label: "Remove item" },
  { value: "change_relationship", label: "Change relationship" },
  { value: "advance_time", label: "Advance time" },
  { value: "change_money", label: "Change money" },
  { value: "play_music", label: "Play music" },
  { value: "stop_music", label: "Stop music" },
  { value: "play_sound", label: "Play sound" },
];

const OPS = ["==", "!=", ">", ">=", "<", "<="];

function scalar(value: unknown): unknown {
  if (typeof value !== "string") return value;
  const text = value.trim();
  if (text === "true") return true;
  if (text === "false") return false;
  if (text !== "" && !Number.isNaN(Number(text))) return Number(text);
  return value;
}

function scalarText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function LogicEditor({
  mode,
  value,
  snapshot,
  onChange,
}: {
  mode: "conditions" | "effects";
  value: ProjectRecord[];
  snapshot: ProjectSnapshot;
  onChange: (value: ProjectRecord[]) => void;
}) {
  const variables = snapshot.entities.variables || [];
  const quests = snapshot.entities.quests || [];
  const items = snapshot.entities.items || [];
  const relationships = snapshot.entities.relationships || [];
  const rows = Array.isArray(value) ? value : [];

  const firstQuest = quests[0];
  const firstRelationship = relationships[0];
  const fresh = (): ProjectRecord => {
    if (mode === "effects") {
      return {
        type: "set_variable",
        variable: variables[0]?.id || "",
        value: variables[0]?.initial ?? 0,
      };
    }
    return {
      type: "variable",
      variable: variables[0]?.id || "",
      op: "==",
      value: variables[0]?.initial ?? 0,
    };
  };

  const update = (index: number, patch: ProjectRecord) =>
    onChange(rows.map((row, position) => (position === index ? { ...row, ...patch } : row)));

  const replace = (index: number, row: ProjectRecord) =>
    onChange(rows.map((item, position) => (position === index ? row : item)));

  const setType = (index: number, type: string) => {
    const row = rows[index];
    if (mode === "conditions") {
      if (type === "variable") {
        replace(index, {
          type,
          variable: row.variable || variables[0]?.id || "",
          op: "==",
          value: row.value ?? variables[0]?.initial ?? 0,
        });
      } else if (type === "quest") {
        replace(index, {
          type,
          quest: row.quest || firstQuest?.id || "",
          stage: row.stage || firstQuest?.initialStage || "start",
          op: "==",
        });
      } else if (type === "item") {
        replace(index, { type, item: row.item || items[0]?.id || "", op: ">=", value: row.value ?? 1 });
      } else if (type === "time") {
        replace(index, { type, weekday: null, daypart: "morning" });
      } else if (type === "money") {
        replace(index, { type, op: ">=", value: 0 });
      } else {
        replace(index, {
          type,
          character: row.character || firstRelationship?.character || "",
          dimension: row.dimension || firstRelationship?.dimension || "",
          op: ">=",
          value: row.value ?? 1,
        });
      }
      return;
    }
    if (type === "set_quest_stage") {
      replace(index, {
        type,
        quest: row.quest || firstQuest?.id || "",
        stage: row.stage || firstQuest?.initialStage || "start",
      });
    } else if (type === "give_item" || type === "remove_item") {
      replace(index, { type, item: row.item || items[0]?.id || "", quantity: row.quantity || 1 });
    } else if (type === "change_relationship") {
      replace(index, {
        type,
        character: row.character || firstRelationship?.character || "",
        dimension: row.dimension || firstRelationship?.dimension || "",
        value: row.value ?? 1,
      });
    } else if (type === "advance_time") {
      replace(index, { type, minutes: row.minutes || 60 });
    } else if (type === "change_money") {
      replace(index, { type, value: row.value ?? 10 });
    } else if (type === "play_music" || type === "play_sound") {
      replace(index, { type, asset: row.asset || "" });
    } else if (type === "stop_music") {
      replace(index, { type });
    } else {
      replace(index, { type, variable: row.variable || variables[0]?.id || "", value: row.value ?? 0 });
    }
  };

  const questStages = (questId: string) => {
    const quest = quests.find((candidate) => candidate.id === questId);
    return quest?.stages || [];
  };

  return (
    <div className="logic-editor">
      <div className="logic-head">
        <span>{mode === "conditions" ? "Conditions" : "Effects"}</span>
        <span className="muted">{mode === "conditions" ? "All must pass" : "Applied in order"}</span>
        <button className="button small" type="button" onClick={() => onChange([...rows, fresh()])}>
          Add {mode === "conditions" ? "condition" : "effect"}
        </button>
      </div>
      {!rows.length && (
        <p className="muted logic-empty">
          {mode === "conditions" ? "Always active — add a gate to make this conditional." : "Nothing changes yet."}
        </p>
      )}
      {rows.map((row, index) => {
        const type = row.type || (mode === "conditions" ? "variable" : "set_variable");
        const options = mode === "conditions" ? CONDITION_TYPES : EFFECT_TYPES;
        return (
          <div className="logic-row" key={index}>
            <select value={type} onChange={(event) => setType(index, event.target.value)}>
              {options.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
            {mode === "conditions" && (
              <>
                {type === "variable" && (
                  <>
                    <select value={row.variable || ""} onChange={(event) => update(index, { variable: event.target.value })}>
                      {variables.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                    <select value={row.op || "=="} onChange={(event) => update(index, { op: event.target.value })}>
                      {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
                    </select>
                    <input value={scalarText(row.value)} onChange={(event) => update(index, { value: scalar(event.target.value) })} />
                  </>
                )}
                {type === "quest" && (
                  <>
                    <select value={row.quest || ""} onChange={(event) => update(index, { quest: event.target.value, stage: questStages(event.target.value)[0]?.id || "start" })}>
                      {quests.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                    <select value={row.op || "=="} onChange={(event) => update(index, { op: event.target.value })}>
                      <option value="==">is</option>
                      <option value="!=">is not</option>
                    </select>
                    <select value={row.stage || ""} onChange={(event) => update(index, { stage: event.target.value })}>
                      {questStages(row.quest || "").map((stage: ProjectRecord) => (
                        <option key={stage.id} value={stage.id}>{stage.name} ({stage.id})</option>
                      ))}
                    </select>
                  </>
                )}
                {type === "item" && (
                  <>
                    <select value={row.item || ""} onChange={(event) => update(index, { item: event.target.value })}>
                      {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                    <select value={row.op || ">="} onChange={(event) => update(index, { op: event.target.value })}>
                      {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
                    </select>
                    <input type="number" min="0" value={row.value ?? 0} onChange={(event) => update(index, { value: Number(event.target.value) })} />
                  </>
                )}
                {type === "time" && (
                  <>
                    <select value={row.weekday || ""} onChange={(event) => update(index, { weekday: event.target.value || null })}>
                      <option value="">Any weekday</option>
                      {["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].map((day) => (
                        <option key={day} value={day}>{day}</option>
                      ))}
                    </select>
                    <select value={row.daypart || ""} onChange={(event) => update(index, { daypart: event.target.value || null })}>
                      <option value="">Any time</option>
                      {["morning", "afternoon", "evening", "night"].map((part) => (
                        <option key={part} value={part}>{part}</option>
                      ))}
                    </select>
                  </>
                )}
                {type === "money" && (
                  <>
                    <select value={row.op || ">="} onChange={(event) => update(index, { op: event.target.value })}>
                      {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
                    </select>
                    <input type="number" min="0" value={row.value ?? 0} onChange={(event) => update(index, { value: Number(event.target.value) })} />
                  </>
                )}
                {type === "relationship" && (
                  <>
                    <select
                      value={(row.character || "") + ":" + (row.dimension || "")}
                      onChange={(event) => {
                        const [character, dimension] = event.target.value.split(":");
                        update(index, { character, dimension });
                      }}
                    >
                      {relationships.map((item) => (
                        <option key={item.id} value={item.character + ":" + item.dimension}>
                          {item.name} ({item.character} · {item.dimension})
                        </option>
                      ))}
                    </select>
                    <select value={row.op || ">="} onChange={(event) => update(index, { op: event.target.value })}>
                      {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
                    </select>
                    <input type="number" value={row.value ?? 0} onChange={(event) => update(index, { value: Number(event.target.value) })} />
                  </>
                )}
              </>
            )}
            {mode === "effects" && (
              <>
                {(type === "set_variable" || type === "add_variable") && (
                  <>
                    <select value={row.variable || ""} onChange={(event) => update(index, { variable: event.target.value })}>
                      {variables.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                    <input value={scalarText(row.value)} onChange={(event) => update(index, { value: scalar(event.target.value) })} />
                  </>
                )}
                {type === "set_quest_stage" && (
                  <>
                    <select value={row.quest || ""} onChange={(event) => update(index, { quest: event.target.value, stage: questStages(event.target.value)[0]?.id || "start" })}>
                      {quests.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                    <select value={row.stage || ""} onChange={(event) => update(index, { stage: event.target.value })}>
                      {questStages(row.quest || "").map((stage: ProjectRecord) => (
                        <option key={stage.id} value={stage.id}>{stage.name} ({stage.id})</option>
                      ))}
                    </select>
                  </>
                )}
                {(type === "give_item" || type === "remove_item") && (
                  <>
                    <select value={row.item || ""} onChange={(event) => update(index, { item: event.target.value })}>
                      {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                    <input type="number" min="1" max="999" value={row.quantity ?? 1} onChange={(event) => update(index, { quantity: Number(event.target.value) })} />
                  </>
                )}
                {type === "advance_time" && (
                  <>
                    <input type="number" min="1" max="10080" value={row.minutes ?? 60} onChange={(event) => update(index, { minutes: Number(event.target.value) })} />
                    <span className="muted">minutes</span>
                  </>
                )}
                {type === "change_money" && (
                  <>
                    <input type="number" value={row.value ?? 0} onChange={(event) => update(index, { value: Number(event.target.value) })} />
                    <span className="muted">money</span>
                  </>
                )}
                {(type === "play_music" || type === "play_sound") && (
                  <AssetSelect
                    value={row.asset}
                    kind="audio"
                    snapshot={snapshot}
                    onChange={(asset) => update(index, { asset })}
                  />
                )}
                {type === "change_relationship" && (
                  <>
                    <select
                      value={(row.character || "") + ":" + (row.dimension || "")}
                      onChange={(event) => {
                        const [character, dimension] = event.target.value.split(":");
                        update(index, { character, dimension });
                      }}
                    >
                      {relationships.map((item) => (
                        <option key={item.id} value={item.character + ":" + item.dimension}>
                          {item.name} ({item.character} · {item.dimension})
                        </option>
                      ))}
                    </select>
                    <input type="number" value={row.value ?? 1} onChange={(event) => update(index, { value: Number(event.target.value) })} />
                  </>
                )}
              </>
            )}
            <button
              className="icon-button"
              type="button"
              title="Remove"
              onClick={() => onChange(rows.filter((_, position) => position !== index))}
            >
              ×
            </button>
          </div>
        );
      })}
    </div>
  );
}
