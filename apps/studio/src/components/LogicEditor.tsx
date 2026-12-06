import type { ProjectRecord, ProjectSnapshot } from "../types";
import AssetSelect from "./AssetSelect";
import ConditionEditor from "./ConditionEditor";

const EFFECT_TYPES = [
  { value: "set_variable", label: "Set variable" },
  { value: "add_variable", label: "Add to variable" },
  { value: "set_quest_stage", label: "Set quest stage" },
  { value: "give_item", label: "Give item" },
  { value: "remove_item", label: "Remove item" },
  { value: "change_relationship", label: "Change relationship" },
  { value: "discover_clue", label: "Discover clue" },
  { value: "advance_time", label: "Advance time" },
  { value: "change_money", label: "Change money" },
  { value: "play_music", label: "Play music" },
  { value: "stop_music", label: "Stop music" },
  { value: "play_sound", label: "Play sound" },
];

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
  value: ProjectRecord[] | ProjectRecord | null;
  snapshot: ProjectSnapshot;
  onChange: (value: ProjectRecord[] | ProjectRecord | null) => void;
}) {
  if (mode === "conditions") {
    return <ConditionEditor value={value} snapshot={snapshot} onChange={onChange} />;
  }

  const variables = snapshot.entities.variables || [];
  const quests = snapshot.entities.quests || [];
  const items = snapshot.entities.items || [];
  const clues = snapshot.entities.clues || [];
  const relationships = snapshot.entities.relationships || [];
  const rows = Array.isArray(value) ? value : [];

  const firstQuest = quests[0];
  const firstRelationship = relationships[0];
  const fresh = (): ProjectRecord => ({
    type: "set_variable",
    variable: variables[0]?.id || "",
    value: variables[0]?.initial ?? 0,
  });

  const update = (index: number, patch: ProjectRecord) =>
    onChange(rows.map((row, position) => (position === index ? { ...row, ...patch } : row)));

  const replace = (index: number, row: ProjectRecord) =>
    onChange(rows.map((item, position) => (position === index ? row : item)));

  const setType = (index: number, type: string) => {
    const row = rows[index];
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
    } else if (type === "discover_clue") {
      replace(index, { type, clue: row.clue || clues[0]?.id || "" });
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
        <span>Effects</span>
        <span className="muted">Applied in order</span>
        <button className="button small" type="button" onClick={() => onChange([...rows, fresh()])}>
          Add effect
        </button>
      </div>
      {!rows.length && <p className="muted logic-empty">Nothing changes yet.</p>}
      {rows.map((row, index) => {
        const type = row.type || "set_variable";
        return (
          <div className="logic-row" key={index}>
            <select value={type} onChange={(event) => setType(index, event.target.value)}>
              {EFFECT_TYPES.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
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
            {type === "discover_clue" && (
              <select value={row.clue || ""} onChange={(event) => update(index, { clue: event.target.value })}>
                {clues.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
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
