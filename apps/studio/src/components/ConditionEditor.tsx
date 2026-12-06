import type { ProjectRecord, ProjectSnapshot } from "../types";

const CONDITION_TYPES = [
  { value: "variable", label: "Variable" },
  { value: "quest", label: "Quest stage" },
  { value: "item", label: "Item count" },
  { value: "relationship", label: "Relationship" },
  { value: "clue", label: "Clue found" },
  { value: "time", label: "Time" },
  { value: "money", label: "Money" },
];

const OPS = ["==", "!=", ">", ">=", "<", "<="];
const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const DAYPARTS = ["morning", "afternoon", "evening", "night"];
const GROUP_TYPES = ["all", "any", "not"];
const MAX_GROUP_DEPTH = 16;

type ConditionNode = ProjectRecord;
type ConditionGroupNode = ProjectRecord & {
  type: "all" | "any" | "not";
  children: ConditionNode[];
};

function isGroup(node: ConditionNode | null | undefined): node is ConditionGroupNode {
  return Boolean(node) && GROUP_TYPES.includes(String(node?.type)) && Array.isArray(node?.children);
}

function normalizeCondition(value: unknown): ConditionGroupNode | null {
  if (value === null || value === undefined) return null;
  if (Array.isArray(value)) {
    return value.length ? { type: "all", children: value } : null;
  }
  if (typeof value !== "object") return null;
  const record = value as ProjectRecord;
  if (isGroup(record)) return record;
  return { type: "all", children: [record] };
}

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

function summary(node: ConditionNode): string {
  if (isGroup(node)) {
    if (node.type === "not") {
      return "NOT " + summary(node.children[0] || { type: "variable" });
    }
    const separator = node.type === "all" ? " AND " : " OR ";
    return "(" + node.children.map(summary).join(separator) + ")";
  }
  switch (node.type) {
    case "variable":
      return (node.variable || "variable") + " " + (node.op || "==") + " " + scalarText(node.value);
    case "quest":
      return (node.quest || "quest") + " " + (node.op === "!=" ? "is not" : "is") + " " + (node.stage || "stage");
    case "item":
      return (node.item || "item") + " " + (node.op || ">=") + " " + scalarText(node.value ?? 0);
    case "relationship":
      return (node.character || "character") + "." + (node.dimension || "dimension") + " " + (node.op || ">=") + " " + scalarText(node.value ?? 0);
    case "clue":
      return (node.clue || "clue") + (node.op === "!=" ? " is not found" : " is found");
    case "time":
      return [node.weekday || "any day", node.daypart || "any time"].join(" / ");
    case "money":
      return "money " + (node.op || ">=") + " " + scalarText(node.value ?? 0);
    default:
      return "condition";
  }
}

function replaceNode(node: ConditionNode, path: number[], next: ConditionNode): ConditionNode {
  if (!path.length) return next;
  if (!isGroup(node)) return node;
  const [index, ...rest] = path;
  return {
    ...node,
    children: node.children.map((child, position) =>
      position === index ? replaceNode(child, rest, next) : child
    ),
  };
}

function removeNode(node: ConditionNode, path: number[]): ConditionNode {
  if (!path.length || !isGroup(node)) return node;
  const [index, ...rest] = path;
  if (!rest.length) {
    return { ...node, children: node.children.filter((_, position) => position !== index) };
  }
  return {
    ...node,
    children: node.children.map((child, position) =>
      position === index ? removeNode(child, rest) : child
    ),
  };
}

function appendNode(node: ConditionNode, path: number[], child: ConditionNode): ConditionNode {
  if (!isGroup(node)) return node;
  if (!path.length) return { ...node, children: [...node.children, child] };
  const [index, ...rest] = path;
  if (!rest.length) {
    return { ...node, children: [...node.children, child] };
  }
  return {
    ...node,
    children: node.children.map((item, position) =>
      position === index ? appendNode(item, rest, child) : item
    ),
  };
}

function nodeAt(node: ConditionNode, path: number[]): ConditionNode {
  let current = node;
  for (const index of path) {
    if (!isGroup(current)) return current;
    current = current.children[index];
  }
  return current;
}

export default function ConditionEditor({
  value,
  snapshot,
  onChange,
}: {
  value: ProjectRecord | ProjectRecord[] | null;
  snapshot: ProjectSnapshot;
  onChange: (value: ConditionGroupNode | null) => void;
}) {
  const variables = snapshot.entities.variables || [];
  const quests = snapshot.entities.quests || [];
  const items = snapshot.entities.items || [];
  const clues = snapshot.entities.clues || [];
  const relationships = snapshot.entities.relationships || [];
  const root = normalizeCondition(value);

  const questStages = (questId: string) => {
    const quest = quests.find((candidate) => candidate.id === questId);
    return quest?.stages || [];
  };

  const fresh = (type = "variable"): ProjectRecord => {
    const variable = variables[0];
    const quest = quests[0];
    const relationship = relationships[0];
    if (type === "quest") {
      return {
        type,
        quest: quest?.id || "",
        stage: quest?.initialStage || questStages(quest?.id || "")[0]?.id || "start",
        op: "==",
      };
    }
    if (type === "item") {
      return { type, item: items[0]?.id || "", op: ">=", value: 1 };
    }
    if (type === "time") {
      return { type, weekday: null, daypart: "morning" };
    }
    if (type === "money") {
      return { type, op: ">=", value: 0 };
    }
    if (type === "relationship") {
      return {
        type,
        character: relationship?.character || "",
        dimension: relationship?.dimension || "",
        op: ">=",
        value: 1,
      };
    }
    if (type === "clue") {
      return { type, clue: clues[0]?.id || "", op: "==" };
    }
    return {
      type: "variable",
      variable: variable?.id || "",
      op: "==",
      value: variable?.initial ?? 0,
    };
  };

  const freshGroup = (): ConditionGroupNode => ({
    type: "all",
    children: [fresh()],
  });

  const updateNode = (path: number[], next: ConditionNode) => {
    if (!root) return;
    onChange(replaceNode(root, path, next) as ConditionGroupNode);
  };

  const addNode = (path: number[], node: ConditionNode) => {
    if (!root) {
      if (isGroup(node)) onChange(node);
      else onChange({ type: "all", children: [node] });
      return;
    }
    onChange(appendNode(root, path, node) as ConditionGroupNode);
  };

  const removeNodeAt = (path: number[]) => {
    if (!root) return;
    if (!path.length) {
      onChange(null);
      return;
    }
    onChange(removeNode(root, path) as ConditionGroupNode);
  };

  const changeGroupType = (path: number[], type: "all" | "any" | "not") => {
    if (!root) return;
    const group = nodeAt(root, path);
    if (!isGroup(group)) return;
    const next =
      type === "not" && group.children.length !== 1
        ? { ...group, type, children: [{ type: "all", children: group.children }] }
        : { ...group, type };
    updateNode(path, next);
  };

  const changeLeafType = (path: number[], type: string) => {
    const current = root ? nodeAt(root, path) : null;
    updateNode(path, { ...fresh(type), ...(current?.type === type ? current : {}) });
  };

  const renderLeaf = (node: ProjectRecord, path: number[], disableRemove: boolean) => {
    const type = node.type || "variable";
    return (
      <div className="logic-row condition-leaf" role="group" aria-label={"Condition: " + summary(node)} key={path.join(".")}>
        <select
          aria-label="Condition type"
          value={type}
          onChange={(event) => changeLeafType(path, event.target.value)}
        >
          {CONDITION_TYPES.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        {type === "variable" && (
          <>
            <select aria-label="Variable" value={node.variable || ""} onChange={(event) => updateNode(path, { ...node, variable: event.target.value })}>
              {variables.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <select aria-label="Comparison" value={node.op || "=="} onChange={(event) => updateNode(path, { ...node, op: event.target.value })}>
              {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
            </select>
            <input aria-label="Value" value={scalarText(node.value)} onChange={(event) => updateNode(path, { ...node, value: scalar(event.target.value) })} />
          </>
        )}
        {type === "quest" && (
          <>
            <select aria-label="Quest" value={node.quest || ""} onChange={(event) => updateNode(path, { ...node, quest: event.target.value, stage: questStages(event.target.value)[0]?.id || "start" })}>
              {quests.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <select aria-label="Quest comparison" value={node.op || "=="} onChange={(event) => updateNode(path, { ...node, op: event.target.value })}>
              <option value="==">is</option>
              <option value="!=">is not</option>
            </select>
            <select aria-label="Quest stage" value={node.stage || ""} onChange={(event) => updateNode(path, { ...node, stage: event.target.value })}>
              {questStages(node.quest || "").map((stage: ProjectRecord) => (
                <option key={stage.id} value={stage.id}>{stage.name} ({stage.id})</option>
              ))}
            </select>
          </>
        )}
        {type === "item" && (
          <>
            <select aria-label="Item" value={node.item || ""} onChange={(event) => updateNode(path, { ...node, item: event.target.value })}>
              {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <select aria-label="Item comparison" value={node.op || ">="} onChange={(event) => updateNode(path, { ...node, op: event.target.value })}>
              {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
            </select>
            <input aria-label="Item quantity" type="number" min="0" value={node.value ?? 0} onChange={(event) => updateNode(path, { ...node, value: Number(event.target.value) })} />
          </>
        )}
        {type === "time" && (
          <>
            <select aria-label="Weekday" value={node.weekday || ""} onChange={(event) => updateNode(path, { ...node, weekday: event.target.value || null })}>
              <option value="">Any weekday</option>
              {WEEKDAYS.map((day) => <option key={day} value={day}>{day}</option>)}
            </select>
            <select aria-label="Day part" value={node.daypart || ""} onChange={(event) => updateNode(path, { ...node, daypart: event.target.value || null })}>
              <option value="">Any time</option>
              {DAYPARTS.map((part) => <option key={part} value={part}>{part}</option>)}
            </select>
          </>
        )}
        {type === "money" && (
          <>
            <select aria-label="Money comparison" value={node.op || ">="} onChange={(event) => updateNode(path, { ...node, op: event.target.value })}>
              {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
            </select>
            <input aria-label="Money amount" type="number" min="0" value={node.value ?? 0} onChange={(event) => updateNode(path, { ...node, value: Number(event.target.value) })} />
          </>
        )}
        {type === "relationship" && (
          <>
            <select
              aria-label="Relationship"
              value={(node.character || "") + ":" + (node.dimension || "")}
              onChange={(event) => {
                const [character, dimension] = event.target.value.split(":");
                updateNode(path, { ...node, character, dimension });
              }}
            >
              {relationships.map((item) => (
                <option key={item.id} value={item.character + ":" + item.dimension}>
                  {item.name} ({item.character} · {item.dimension})
                </option>
              ))}
            </select>
            <select aria-label="Relationship comparison" value={node.op || ">="} onChange={(event) => updateNode(path, { ...node, op: event.target.value })}>
              {OPS.map((op) => <option key={op} value={op}>{op}</option>)}
            </select>
            <input aria-label="Relationship value" type="number" value={node.value ?? 0} onChange={(event) => updateNode(path, { ...node, value: Number(event.target.value) })} />
          </>
        )}
        {type === "clue" && (
          <>
            <select aria-label="Clue" value={node.clue || ""} onChange={(event) => updateNode(path, { ...node, clue: event.target.value })}>
              {clues.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <select aria-label="Clue comparison" value={node.op || "=="} onChange={(event) => updateNode(path, { ...node, op: event.target.value })}>
              <option value="==">is found</option>
              <option value="!=">is not found</option>
            </select>
          </>
        )}
        <button
          className="icon-button danger-text"
          type="button"
          title={disableRemove ? "A group needs at least one condition" : "Remove condition"}
          aria-label="Remove condition"
          disabled={disableRemove}
          onClick={() => removeNodeAt(path)}
        >
          ×
        </button>
      </div>
    );
  };

  const renderGroup = (group: ConditionGroupNode, path: number[], depth: number, rootGroup: boolean) => {
    const isNot = group.type === "not";
    const disableRemove = isNot || group.children.length <= 1;
    const disableAdd = depth >= MAX_GROUP_DEPTH;
    return (
      <div
        className={"condition-group" + (rootGroup ? " root" : "")}
        role="group"
        aria-label={(isNot ? "Not group" : group.type === "all" ? "All group" : "Any group") + " at depth " + (depth + 1)}
        key={path.length ? path.join(".") : "root"}
      >
        <div className="condition-group-head">
          <span className="condition-badge">{isNot ? "NOT" : "Group"}</span>
          <label className="condition-operator">
            <span className="sr-only">Boolean operator</span>
            <select
              aria-label="Boolean operator"
              value={group.type}
              onChange={(event) => changeGroupType(path, event.target.value as "all" | "any" | "not")}
            >
              <option value="all">All must pass</option>
              <option value="any">Any may pass</option>
              <option value="not">Not (one condition)</option>
            </select>
          </label>
          <span className="condition-summary" title={summary(group)}>{summary(group)}</span>
          <span className="muted condition-depth">depth {depth + 1}/{MAX_GROUP_DEPTH}</span>
          <div className="condition-actions">
            <button
              className="button small"
              type="button"
              disabled={isNot || disableAdd}
              title={isNot ? "NOT uses exactly one child" : "Add condition to this group"}
              onClick={() => addNode(path, fresh())}
            >
              + Condition
            </button>
            <button
              className="button small"
              type="button"
              disabled={isNot || disableAdd}
              title={isNot ? "NOT uses exactly one child" : "Add a nested group"}
              onClick={() => addNode(path, freshGroup())}
            >
              + Group
            </button>
            {!rootGroup && (
              <button
                className="button small danger-text"
                type="button"
                onClick={() => removeNodeAt(path)}
              >
                Remove group
              </button>
            )}
          </div>
        </div>
        <div className="condition-group-body">
          {group.children.map((child, index) => {
            const childPath = [...path, index];
            return isGroup(child)
              ? renderGroup(child, childPath, depth + 1, false)
              : renderLeaf(child, childPath, disableRemove);
          })}
        </div>
        {isNot && <p className="muted condition-hint">NOT passes when its single child fails.</p>}
      </div>
    );
  };

  return (
    <div className="logic-editor condition-editor">
      <div className="logic-head">
        <span>Conditions</span>
        <span className="muted">Nested groups · blank means always active</span>
        {root ? (
          <button className="button small" type="button" onClick={() => onChange(null)}>Clear all</button>
        ) : (
          <button className="button small" type="button" onClick={() => onChange(freshGroup())}>Add condition</button>
        )}
      </div>
      {!root ? (
        <p className="muted logic-empty">Always active — add a group or condition to make this conditional.</p>
      ) : (
        renderGroup(root, [], 0, true)
      )}
    </div>
  );
}
