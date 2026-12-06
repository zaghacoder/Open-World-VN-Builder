import { useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "../api";
import { DraftHistory } from "../history";
import { clearRecovery, readRecovery, writeRecovery, type RecoveryEntry } from "../recovery";
import { confirmDiscardChanges, useDirtyGuard } from "../unsaved";
import {
  ApiError,
  KIND_SINGULAR,
  type EntityKind,
  type Issue,
  type ProjectRecord,
  type ProjectSnapshot,
} from "../types";
import AssetSelect from "./AssetSelect";
import DialogueGraph from "./DialogueGraph";
import LogicEditor from "./LogicEditor";
import SceneTimeline from "./SceneTimeline";

type Field = {
  key: string;
  label: string;
  type?: "text" | "textarea" | "number" | "color" | "select" | "checkbox" | "csv" | "json";
  options?: Array<{ value: string; label: string }>;
  dynamic?: "characters" | "nodeIds" | "quests" | "locations" | "dialogues" | "sprites";
  assetKind?: "image" | "audio" | "font";
  allowEmpty?: boolean;
  help?: string;
};

const FIELDS: Record<EntityKind, Field[]> = {
  characters: [
    { key: "name", label: "Name" },
    { key: "title", label: "Title" },
    { key: "dialogueColor", label: "Dialogue colour", type: "color" },
    { key: "portrait", label: "Portrait asset", assetKind: "image", help: "Registered image inside assets/" },
    { key: "voice", label: "Voice prefix", help: "Path inside assets/ used for automatic voice lines" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  locations: [
    { key: "name", label: "Name" },
    { key: "region", label: "Region" },
    { key: "background", label: "Background asset", assetKind: "image", help: "Registered image inside assets/" },
    { key: "music", label: "Music", assetKind: "audio", help: "Registered audio inside assets/" },
    { key: "ambience", label: "Ambience", assetKind: "audio", help: "Looping registered audio inside assets/" },
    { key: "connections", label: "Connections", type: "csv", help: "Location IDs, comma separated" },
    { key: "travelMinutes", label: "Travel minutes", type: "number" },
    { key: "mapX", label: "Map X", type: "number", help: "0–1000; set both X and Y or leave both empty." },
    { key: "mapY", label: "Map Y", type: "number", help: "0–1000; set both X and Y or leave both empty." },
    { key: "description", label: "Description", type: "textarea" },
  ],
  variables: [
    { key: "name", label: "Name" },
    {
      key: "type",
      label: "Type",
      type: "select",
      options: ["int", "float", "bool", "string"].map((value) => ({ value, label: value })),
    },
    { key: "initial", label: "Initial value", type: "json" },
    { key: "scope", label: "Scope", type: "select", options: [
      { value: "player", label: "player" },
      { value: "world", label: "world" },
    ] },
    { key: "minimum", label: "Minimum", type: "number" },
    { key: "maximum", label: "Maximum", type: "number" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  dialogues: [
    { key: "name", label: "Name" },
    { key: "entry", label: "Entry node", type: "select", dynamic: "nodeIds" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  scenes: [
    { key: "name", label: "Name" },
    { key: "location", label: "Location", type: "select", dynamic: "locations", allowEmpty: true },
    { key: "background", label: "Background asset", assetKind: "image" },
    { key: "music", label: "Music", assetKind: "audio", help: "Overrides the location music while this scene runs" },
    { key: "ambience", label: "Ambience", assetKind: "audio", help: "Looping registered audio inside assets/" },
    {
      key: "transition",
      label: "Opening transition",
      type: "select",
      options: ["none", "fade", "dissolve", "pixellate", "wipeleft", "wiperight", "move"].map(
        (value) => ({ value, label: value })
      ),
    },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  events: [
    { key: "name", label: "Name" },
    { key: "trigger", label: "Trigger", type: "select", options: [
      { value: "start", label: "start" },
      { value: "dialogue_end", label: "dialogue_end" },
      { value: "travel", label: "travel" },
    ] },
    { key: "priority", label: "Priority", type: "number" },
    { key: "once", label: "Fire once", type: "checkbox" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  endings: [
    { key: "name", label: "Name" },
    { key: "priority", label: "Priority", type: "number", help: "Highest matching ending wins." },
    { key: "hidden", label: "Hidden until unlocked", type: "checkbox" },
    { key: "epilogue", label: "Epilogue", type: "textarea" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  schedules: [
    { key: "name", label: "Name" },
    { key: "character", label: "Character", type: "select", dynamic: "characters" },
    { key: "location", label: "Location", type: "select", dynamic: "locations" },
    { key: "weekdays", label: "Weekdays", type: "csv", help: "Empty means every day. monday, tuesday, …" },
    { key: "startMinute", label: "Start minute", type: "number", help: "Minutes after midnight." },
    { key: "endMinute", label: "End minute", type: "number", help: "Cross-midnight windows are allowed." },
    { key: "activity", label: "Activity" },
    { key: "priority", label: "Priority", type: "number" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  encounters: [
    { key: "name", label: "Name" },
    { key: "location", label: "Location", type: "select", dynamic: "locations" },
    { key: "character", label: "Character", type: "select", dynamic: "characters", allowEmpty: true, help: "Blank means no character requirement." },
    { key: "dialogue", label: "Dialogue", type: "select", dynamic: "dialogues" },
    { key: "priority", label: "Priority", type: "number" },
    { key: "once", label: "Once only", type: "checkbox" },
    { key: "cooldownMinutes", label: "Cooldown minutes", type: "number" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  actions: [
    { key: "name", label: "Name" },
    { key: "category", label: "Category", help: "Groups actions in the native hub." },
    { key: "order", label: "Order", type: "number" },
    {
      key: "locations",
      label: "Locations",
      type: "csv",
      help: "Location IDs, comma separated. Empty means the action is available everywhere.",
    },
    {
      key: "dialogue",
      label: "Dialogue",
      type: "select",
      dynamic: "dialogues",
      allowEmpty: true,
      help: "Optional dialogue played after the action result.",
    },
    {
      key: "cost",
      label: "Cost (JSON)",
      type: "json",
      help: "minutes, money, variables [{variable, amount}], items [{item, quantity}].",
    },
    { key: "resultText", label: "Result text", type: "textarea" },
    { key: "lockedText", label: "Locked reason" },
    { key: "once", label: "Once only", type: "checkbox" },
    { key: "oncePerDay", label: "Once per day", type: "checkbox" },
    { key: "cooldownMinutes", label: "Cooldown minutes", type: "number" },
    { key: "hidden", label: "Hidden", type: "checkbox" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  quests: [
    { key: "name", label: "Name" },
    { key: "initialStage", label: "Initial stage", type: "text" },
    { key: "stages", label: "Stages (JSON)", type: "json", help: "Each stage may set outcome: active, complete, or failed." },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  clues: [
    { key: "name", label: "Name" },
    { key: "category", label: "Category" },
    { key: "order", label: "Order", type: "number" },
    { key: "initial", label: "Starts discovered", type: "checkbox" },
    { key: "hidden", label: "Hidden from the starting journal", type: "checkbox" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  sprites: [
    { key: "name", label: "Name" },
    { key: "character", label: "Character", type: "select", dynamic: "characters" },
    { key: "base", label: "Base image", assetKind: "image", help: "Registered image inside assets/. Optional when layers are used." },
    {
      key: "layers",
      label: "Layers",
      type: "json",
      help: "Array of {id, attributes: [{id, image, default}]} layer objects; attribute ids become Ren'Py attributes.",
    },
    {
      key: "position",
      label: "Stage position",
      type: "select",
      options: ["left", "center", "right"].map((value) => ({ value, label: value })),
    },
    { key: "zoom", label: "Zoom", type: "number", help: "0.1–3.0" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  items: [
    { key: "name", label: "Name" },
    { key: "itemType", label: "Item type", type: "select", options: [
      "key", "consumable", "equipment", "material",
    ].map((value) => ({ value, label: value })) },
    { key: "stackable", label: "Stackable", type: "checkbox" },
    { key: "icon", label: "Icon asset", assetKind: "image", help: "Registered image inside assets/" },
    { key: "value", label: "Value", type: "number" },
    { key: "initialQuantity", label: "Starting quantity", type: "number", help: "Non-stackable items are capped at 1." },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
  relationships: [
    { key: "name", label: "Name" },
    { key: "character", label: "Character", type: "select", dynamic: "characters" },
    { key: "dimension", label: "Dimension" },
    { key: "initial", label: "Initial", type: "number" },
    { key: "minimum", label: "Minimum", type: "number" },
    { key: "maximum", label: "Maximum", type: "number" },
    { key: "tags", label: "Tags", type: "csv" },
    { key: "description", label: "Description", type: "textarea" },
  ],
};

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value));
}

function uniqueId(base: string, records: ProjectRecord[]): string {
  const ids = new Set(records.map((record) => record.id));
  if (!ids.has(base)) return base;
  for (let index = 2; index < 1000; index += 1) {
    const candidate = base + "_" + index;
    if (!ids.has(candidate)) return candidate;
  }
  return base + "_" + Date.now();
}

function blankRecord(kind: EntityKind, snapshot: ProjectSnapshot): ProjectRecord {
  const records = snapshot.entities[kind] || [];
  const character = snapshot.entities.characters?.[0]?.id || "mara";
  const quest = snapshot.entities.quests?.[0];
  const base = KIND_SINGULAR[kind].toLowerCase().replace(/[^a-z0-9]+/g, "_");
  const id = uniqueId(base, records);
  if (kind === "characters") {
    return { id, name: "New Character", title: "", description: "", tags: [], dialogueColor: "#f0c987" };
  }
  if (kind === "locations") {
    return {
      id,
      name: "New Location",
      region: "",
      description: "",
      tags: [],
      connections: [],
      travelMinutes: 15,
      mapX: null,
      mapY: null,
    };
  }
  if (kind === "variables") {
    return { id, name: "New Variable", type: "int", scope: "player", initial: 0, minimum: 0, maximum: 100, tags: [], description: "" };
  }
  if (kind === "dialogues") {
    return {
      id,
      name: "New Dialogue",
      description: "",
      tags: [],
      entry: "n1",
      nodes: [{ id: "n1", type: "say", text: "A new scene begins." }],
      extensions: { studio: { positions: { n1: { x: 80, y: 80 } } } },
    };
  }
  if (kind === "scenes") {
    return {
      id,
      name: "New Scene",
      description: "",
      tags: [],
      location: snapshot.entities.locations?.[0]?.id || null,
      background: null,
      steps: [
        {
          id: "step1",
          dialogue: snapshot.entities.dialogues?.[0]?.id || "",
          note: "",
          conditions: null,
          effects: [],
        },
      ],
    };
  }
  if (kind === "endings") {
    return {
      id,
      name: "New Ending",
      description: "",
      tags: [],
      priority: 0,
      hidden: false,
      epilogue: "",
      conditions: quest
        ? {
            type: "all",
            children: [
              { type: "quest", quest: quest.id, stage: quest.initialStage || quest.stages?.[0]?.id, op: "==" },
            ],
          }
        : null,
      effects: [],
    };
  }
  if (kind === "events") {
    return {
      id,
      name: "New Event",
      description: "",
      tags: [],
      trigger: "start",
      priority: 0,
      once: true,
      conditions: null,
      effects: quest
        ? [{ type: "set_quest_stage", quest: quest.id, stage: quest.initialStage || quest.stages?.[0]?.id }]
        : [],
    };
  }
  if (kind === "quests") {
    return {
      id,
      name: "New Quest",
      description: "",
      tags: [],
      initialStage: "start",
      stages: [{ id: "start", name: "Begin", description: "" }],
    };
  }
  if (kind === "schedules") {
    return {
      id,
      name: "New Schedule",
      description: "",
      tags: [],
      character,
      location: snapshot.entities.locations?.[0]?.id || null,
      weekdays: [],
      startMinute: 480,
      endMinute: 1080,
      activity: "",
      priority: 0,
      conditions: null,
    };
  }
  if (kind === "encounters") {
    return {
      id,
      name: "New Encounter",
      description: "",
      tags: [],
      location: snapshot.entities.locations?.[0]?.id || null,
      character,
      dialogue: snapshot.entities.dialogues?.[0]?.id || "",
      priority: 0,
      once: true,
      cooldownMinutes: 0,
      conditions: null,
      effects: [],
    };
  }
  if (kind === "actions") {
    return {
      id,
      name: "New Action",
      description: "",
      tags: [],
      locations: [],
      category: "General",
      order: 0,
      hidden: false,
      conditions: null,
      effects: [],
      cost: { minutes: 0, money: 0, variables: [], items: [] },
      resultText: "",
      lockedText: "Not available right now.",
      dialogue: null,
      once: false,
      oncePerDay: false,
      cooldownMinutes: 0,
    };
  }
  if (kind === "clues") {
    return {
      id,
      name: "New Clue",
      description: "",
      tags: [],
      category: "Evidence",
      order: 0,
      hidden: false,
      initial: false,
    };
  }
  if (kind === "sprites") {
    return {
      id,
      name: "New Sprite",
      description: "",
      tags: [],
      character,
      base: null,
      layers: [],
      position: "center",
      zoom: 1,
    };
  }
  if (kind === "items") {
    return {
      id,
      name: "New Item",
      description: "",
      tags: [],
      itemType: "key",
      stackable: false,
      value: 0,
      initialQuantity: 0,
    };
  }
  return {
    id,
    name: "New Relationship",
    description: "",
    tags: [],
    character,
    dimension: "trust",
    initial: 0,
    minimum: -10,
    maximum: 10,
  };
}

function JsonField({
  value,
  onChange,
  rows,
}: {
  value: unknown;
  onChange: (value: unknown) => void;
  rows?: number;
}) {
  const [text, setText] = useState(() => JSON.stringify(value ?? null, null, 2));
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setText(JSON.stringify(value ?? null, null, 2));
  }, [value]);
  return (
    <div className="json-field">
      <textarea
        rows={rows || 5}
        value={text}
        spellCheck={false}
        onChange={(event) => {
          setText(event.target.value);
          try {
            onChange(JSON.parse(event.target.value));
            setError(null);
          } catch {
            setError("Invalid JSON — not applied yet");
          }
        }}
      />
      {error && <span className="field-error">{error}</span>}
    </div>
  );
}

function FieldInput({
  field,
  value,
  record,
  snapshot,
  disabled,
  onChange,
}: {
  field: Field;
  value: any;
  record: ProjectRecord;
  snapshot: ProjectSnapshot;
  disabled?: boolean;
  onChange: (value: any) => void;
}) {
  const type = field.type || "text";
  if (field.assetKind) {
    return (
      <AssetSelect
        value={value}
        kind={field.assetKind}
        snapshot={snapshot}
        onChange={onChange}
      />
    );
  }
  if (type === "checkbox") {
    return (
      <label className="check-row">
        <input type="checkbox" checked={Boolean(value)} onChange={(event) => onChange(event.target.checked)} />
        <span>{field.label}</span>
      </label>
    );
  }
  if (type === "csv") {
    return (
      <input
        value={Array.isArray(value) ? value.join(", ") : value || ""}
        onChange={(event) =>
          onChange(
            event.target.value
              .split(",")
              .map((item) => item.trim())
              .filter(Boolean)
          )
        }
      />
    );
  }
  if (type === "json") {
    return <JsonField value={value} onChange={onChange} rows={field.key === "initial" ? 3 : 7} />;
  }
  if (type === "select") {
    let options = field.options || [];
    if (field.dynamic === "characters") {
      options = (snapshot.entities.characters || []).map((item) => ({ value: item.id, label: item.name }));
    } else if (field.dynamic === "nodeIds") {
      options = (record.nodes || []).map((node: ProjectRecord) => ({ value: node.id, label: node.id }));
    } else if (field.dynamic === "quests") {
      options = (snapshot.entities.quests || []).map((item) => ({ value: item.id, label: item.name }));
    } else if (field.dynamic === "locations") {
      options = (snapshot.entities.locations || []).map((item) => ({ value: item.id, label: item.name }));
    } else if (field.dynamic === "dialogues") {
      options = (snapshot.entities.dialogues || []).map((item) => ({ value: item.id, label: item.name }));
    } else if (field.dynamic === "sprites") {
      options = (snapshot.entities.sprites || []).map((item) => ({ value: item.id, label: item.name }));
    }
    if (field.allowEmpty) {
      options = [{ value: "", label: "(none)" }, ...options];
    }
    return (
      <select
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value === "" && field.allowEmpty ? null : event.target.value)}
        disabled={disabled}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }
  if (type === "textarea") {
    return <textarea rows={4} value={value ?? ""} onChange={(event) => onChange(event.target.value)} />;
  }
  if (type === "number") {
    return (
      <input
        type="number"
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value === "" ? null : Number(event.target.value))}
      />
    );
  }
  if (type === "color") {
    return (
      <div className="color-row">
        <input type="color" value={value || "#e8e8e8"} onChange={(event) => onChange(event.target.value)} />
        <input value={value || ""} onChange={(event) => onChange(event.target.value)} />
      </div>
    );
  }
  return (
    <input
      value={value ?? ""}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function DialogueInspector({
  record,
  speakers,
  selected,
  snapshot,
  onChange,
  onSelect,
}: {
  record: ProjectRecord;
  speakers: string[];
  selected: string | null;
  snapshot: ProjectSnapshot;
  onChange: (record: ProjectRecord) => void;
  onSelect: (id: string | null) => void;
}) {
  const nodes: ProjectRecord[] = record.nodes || [];
  const node = nodes.find((item) => item.id === selected) || null;
  const spriteOptions: ProjectRecord[] = snapshot.entities.sprites || [];
  const cue = node?.sprite || null;
  const cueSprite = spriteOptions.find((item) => item.id === cue?.sprite) || null;
  const cueAttributes: string[] = (cueSprite?.layers || []).flatMap((layer: ProjectRecord) =>
    (layer.attributes || []).map((attribute: ProjectRecord) => attribute.id)
  );
  const setCue = (sprite: string, action = "show", attributes: string[] = []) => {
    updateNode({ sprite: sprite ? { sprite, action, attributes } : null });
  };
  const updateNode = (patch: ProjectRecord) => {
    if (!node) return;
    onChange({
      ...record,
      nodes: nodes.map((item) => (item.id === node.id ? { ...item, ...patch } : item)),
    });
  };
  const updateChoice = (index: number, patch: ProjectRecord) => {
    if (!node) return;
    const choices = (node.choices || []).map((choice: ProjectRecord, position: number) =>
      position === index ? { ...choice, ...patch } : choice
    );
    updateNode({ choices });
  };
  const newChoiceId = () => {
    const used = new Set(
      nodes.flatMap((item) => (item.choices || []).map((choice: ProjectRecord) => choice.id))
    );
    for (let index = 1; index < 1000; index += 1) {
      const id = "choice_" + index;
      if (!used.has(id)) return id;
    }
    return "choice_" + Date.now();
  };
  const addChoice = () => {
    if (!node) return;
    const choices = node.choices || [];
    const target = nodes.find((item) => item.id !== node.id)?.id || record.entry;
    updateNode({
      choices: [
        ...choices,
        { id: newChoiceId(), text: "New choice", target, conditions: null, lineId: null },
      ],
    });
  };
  const removeChoice = (index: number) => {
    if (!node) return;
    updateNode({ choices: (node.choices || []).filter((_: unknown, position: number) => position !== index) });
  };
  const setNodeType = (type: string) => {
    if (!node) return;
    const fallback = nodes.find((item) => item.id !== node.id)?.id || record.entry;
    if (type === "say") {
      updateNode({
        type,
        text: node.text || "New line.",
        effects: [],
        choices: [],
        target: null,
        lineId: null,
      });
    } else if (type === "choice") {
      updateNode({
        type,
        text: null,
        speaker: null,
        lineId: null,
        target: null,
        next: null,
        effects: [],
        choices: [
          { id: newChoiceId(), text: "New choice", target: fallback, conditions: null, lineId: null },
        ],
      });
    } else if (type === "jump") {
      updateNode({
        type,
        text: null,
        speaker: null,
        lineId: null,
        next: null,
        choices: [],
        effects: [],
        target: fallback,
      });
    } else if (type === "effect") {
      updateNode({
        type,
        text: null,
        speaker: null,
        lineId: null,
        target: null,
        choices: [],
        effects: node.effects || [],
      });
    } else {
      updateNode({
        type,
        text: null,
        speaker: null,
        lineId: null,
        target: null,
        next: null,
        choices: [],
        effects: [],
      });
    }
  };
  const addNode = (type: string) => {
    const id = uniqueId("n" + (nodes.length + 1), nodes);
    const fallback = nodes.find((item) => item.id !== record.entry)?.id || record.entry;
    let nextNodes = [...nodes];
    let previousNext: string | null = null;
    if (selected) {
      const parent = nodes.find((item) => item.id === selected);
      if (parent && parent.type !== "choice" && parent.type !== "jump" && parent.type !== "end") {
        previousNext = parent.next || null;
        nextNodes = nodes.map((item) =>
          item.id === parent.id ? { ...item, next: id } : item
        );
      }
    }
    const fresh: ProjectRecord =
      type === "choice"
        ? {
            id,
            type,
            choices: [
              {
                id: newChoiceId(),
                text: "New choice",
                target: previousNext || fallback,
                conditions: null,
                lineId: null,
              },
            ],
          }
        : type === "end"
          ? { id, type }
          : { id, type: "say", text: "New line.", next: previousNext };
    onChange({ ...record, nodes: [...nextNodes, fresh] });
    onSelect(id);
  };
  const removeNode = () => {
    if (!node) return;
    const replacement = node.next || null;
    const remaining = nodes
      .filter((item) => item.id !== node.id)
      .map((item): ProjectRecord => ({
        ...item,
        next: item.next === node.id ? replacement : item.next,
        target: item.target === node.id ? replacement : item.target,
        choices: (item.choices || [])
          .map((choice: ProjectRecord) =>
            choice.target === node.id && replacement ? { ...choice, target: replacement } : choice
          )
          .filter((choice: ProjectRecord) => choice.target !== node.id),
      }));
    onChange({
      ...record,
      entry:
        record.entry === node.id ? replacement || remaining[0]?.id || "" : record.entry,
      nodes: remaining,
    });
    onSelect(null);
  };
  return (
    <div className="graph-editor">
      <DialogueGraph dialogue={record} selected={selected} onSelect={onSelect} onChange={onChange} />
      <div className="graph-toolbar">
        <button className="button small" onClick={() => addNode("say")}>Add line</button>
        <button className="button small" onClick={() => addNode("choice")}>Add choice</button>
        <button className="button small" onClick={() => addNode("end")}>Add end</button>
        <span className="muted">{nodes.length} nodes · drag to arrange · select to edit</span>
      </div>
      {node ? (
        <div className="node-inspector">
          <div className="inspector-head">
            <strong>{node.id}</strong>
            <span className="pill">{node.type}</span>
            <button
              className="button danger small"
              onClick={removeNode}
              disabled={nodes.length <= 1}
              title={nodes.length <= 1 ? "A dialogue needs at least one node" : "Delete node"}
            >
              Delete node
            </button>
          </div>
          <div className="form-grid compact">
            <label>Type
              <select value={node.type} onChange={(event) => setNodeType(event.target.value)}>
                {["say", "choice", "jump", "effect", "end"].map((type) => (
                  <option key={type} value={type}>{type}</option>
                ))}
              </select>
            </label>
            {node.type === "say" && (
              <>
                <label>Speaker
                  <select value={node.speaker || ""} onChange={(event) => updateNode({ speaker: event.target.value || null })}>
                    <option value="">Narrator</option>
                    {speakers.map((id) => <option key={id} value={id}>{id}</option>)}
                  </select>
                </label>
                <label className="span-2">Text
                  <textarea rows={3} value={node.text || ""} onChange={(event) => updateNode({ text: event.target.value })} />
                </label>
                <label>Localization ID
                  <input
                    value={node.lineId || ""}
                    placeholder={"line_" + record.id + "_" + node.id}
                    onChange={(event) => updateNode({ lineId: event.target.value || null })}
                  />
                  <small>Stable translation key. Leave blank to use the placeholder.</small>
                </label>
                <label>Next node
                  <select value={node.next || ""} onChange={(event) => updateNode({ next: event.target.value || null })}>
                    <option value="">Return / end</option>
                    {nodes.filter((item) => item.id !== node.id).map((item) => (
                      <option key={item.id} value={item.id}>{item.id}</option>
                    ))}
                  </select>
                </label>
                <div className="span-2 presentation-cue">
                  <div className="logic-head">
                    <span>Sprite &amp; sound cue</span>
                    <span className="muted">Applied as this line is shown.</span>
                  </div>
                  <div className="form-grid compact">
                    <label>Sprite
                      <select
                        value={cue?.sprite || ""}
                        onChange={(event) => setCue(event.target.value)}
                      >
                        <option value="">No change</option>
                        {spriteOptions.map((item) => (
                          <option key={item.id} value={item.id}>{item.name || item.id}</option>
                        ))}
                      </select>
                    </label>
                    <label>Action
                      <select
                        value={cue?.action || "show"}
                        disabled={!cue}
                        onChange={(event) =>
                          setCue(
                            cue?.sprite || "",
                            event.target.value,
                            event.target.value === "hide" ? [] : cue?.attributes || []
                          )
                        }
                      >
                        <option value="show">show</option>
                        <option value="hide">hide</option>
                      </select>
                    </label>
                    <label>Attributes
                      <input
                        value={(cue?.attributes || []).join(", ")}
                        disabled={!cue || cue?.action === "hide"}
                        placeholder={cueAttributes.join(", ")}
                        onChange={(event) =>
                          setCue(
                            cue?.sprite || "",
                            cue?.action || "show",
                            event.target.value.split(",").map((value) => value.trim()).filter(Boolean)
                          )
                        }
                      />
                      <small>Available: {cueAttributes.join(", ") || "none defined"}</small>
                    </label>
                    <label>Sound effect
                      <AssetSelect
                        value={node.sound}
                        kind="audio"
                        snapshot={snapshot}
                        onChange={(sound) => updateNode({ sound })}
                      />
                    </label>
                  </div>
                </div>
              </>
            )}
            {node.type === "choice" && (
              <div className="span-2 choice-list">
                <div className="logic-head">
                  <span>Choices</span>
                  <span className="muted">Conditions hide an option when they fail.</span>
                  <button className="button small" type="button" onClick={addChoice}>Add choice</button>
                </div>
                {(node.choices || []).map((choice: ProjectRecord, index: number) => (
                  <div className="choice-card" key={index}>
                    <div className="choice-head">
                      <strong>Choice {index + 1}</strong>
                      <button
                        className="icon-button danger-text"
                        type="button"
                        title="Remove choice"
                        disabled={(node.choices || []).length <= 1}
                        onClick={() => removeChoice(index)}
                      >
                        ×
                      </button>
                    </div>
                    <div className="form-grid compact">
                      <label>Text
                        <input value={choice.text || ""} onChange={(event) => updateChoice(index, { text: event.target.value })} />
                      </label>
                      <label>Choice ID
                        <input
                          value={choice.id || ""}
                          placeholder="choice_1"
                          onChange={(event) => updateChoice(index, { id: event.target.value || null })}
                        />
                      </label>
                      <label>Target node
                        <select value={choice.target || ""} onChange={(event) => updateChoice(index, { target: event.target.value })}>
                          {nodes.filter((item) => item.id !== node.id).map((item) => (
                            <option key={item.id} value={item.id}>{item.id}</option>
                          ))}
                        </select>
                      </label>
                      <label>Localization ID
                        <input
                          value={choice.lineId || ""}
                          placeholder={
                            "line_" +
                            record.id +
                            "_" +
                            (choice.id || node.id + "_c" + (index + 1))
                          }
                          onChange={(event) => updateChoice(index, { lineId: event.target.value || null })}
                        />
                      </label>
                      <label className="span-2">Tooltip
                        <input value={choice.tooltip || ""} onChange={(event) => updateChoice(index, { tooltip: event.target.value })} />
                      </label>
                      <div className="span-2">
                        <LogicEditor
                          mode="conditions"
                          value={choice.conditions || null}
                          snapshot={snapshot}
                          onChange={(conditions) => updateChoice(index, { conditions })}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {node.type === "jump" && (
              <label>Target
                <select value={node.target || ""} onChange={(event) => updateNode({ target: event.target.value })}>
                  {nodes.filter((item) => item.id !== node.id).map((item) => (
                    <option key={item.id} value={item.id}>{item.id}</option>
                  ))}
                </select>
              </label>
            )}
            {node.type === "effect" && (
              <>
                <label>Next node
                  <select value={node.next || ""} onChange={(event) => updateNode({ next: event.target.value || null })}>
                    <option value="">Return / end</option>
                    {nodes.filter((item) => item.id !== node.id).map((item) => (
                      <option key={item.id} value={item.id}>{item.id}</option>
                    ))}
                  </select>
                </label>
                <div className="span-2">
                  <LogicEditor
                    mode="effects"
                    value={node.effects || []}
                    snapshot={snapshot}
                    onChange={(effects) => updateNode({ effects })}
                  />
                </div>
              </>
            )}
            {node.type === "end" && (
              <p className="muted span-2">This node returns control to the scene or ending resolver.</p>
            )}
          </div>
        </div>
      ) : (
        <p className="muted inspector-hint">Select a node to edit its fields. Graph edges follow next/target/choice targets.</p>
      )}
    </div>
  );
}

export default function EntityWorkspace({
  kind,
  snapshot,
  onSnapshot,
  notify,
}: {
  kind: EntityKind;
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
  notify: (message: string) => void;
}) {
  const records = snapshot.entities[kind] || [];
  const [selectedId, setSelectedId] = useState<string | null>(records[0]?.id || null);
  const [draft, setDraftState] = useState<ProjectRecord | null>(records[0] ? clone(records[0]) : null);
  const [isNew, setIsNew] = useState(false);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [historyTick, setHistoryTick] = useState(0);
  const [recovery, setRecovery] = useState<RecoveryEntry | null>(null);
  const draftRef = useRef<ProjectRecord | null>(draft);
  const dirtyRef = useRef(false);
  const recoveryRef = useRef<RecoveryEntry | null>(null);
  const historyRef = useRef(new DraftHistory<ProjectRecord>());

  const replaceDraft = (next: ProjectRecord | null, resetHistory = false) => {
    draftRef.current = next;
    setDraftState(next);
    if (resetHistory) {
      historyRef.current.clear();
      setHistoryTick((value) => value + 1);
    }
  };

  const applyDraft = (
    next: ProjectRecord | ((current: ProjectRecord) => ProjectRecord),
    key = "other"
  ) => {
    const current = draftRef.current;
    if (!current) return;
    const resolved = typeof next === "function" ? next(current) : next;
    if (JSON.stringify(resolved) === JSON.stringify(current)) return;
    historyRef.current.record(clone(current), key);
    draftRef.current = resolved;
    setDraftState(resolved);
    setHistoryTick((value) => value + 1);
  };

  useEffect(() => {
    setFilter("");
    setError(null);
    setIssues([]);
    setSelectedNode(null);
    recoveryRef.current = null;
    setRecovery(null);
    historyRef.current.clear();
    setHistoryTick((value) => value + 1);
    const recovered = readRecovery(snapshot.root, kind);
    if (recovered) {
      setSelectedId(recovered.id);
      replaceDraft(clone(recovered.draft));
      setIsNew(recovered.isNew);
      recoveryRef.current = recovered;
      setRecovery(recovered);
      return;
    }
    const first = snapshot.entities[kind]?.[0] || null;
    setSelectedId(first?.id || null);
    replaceDraft(first ? clone(first) : null);
    setIsNew(false);
  }, [kind, snapshot.root]);

  useEffect(() => {
    if (!selectedId || isNew || recovery || recoveryRef.current) return;
    if (dirtyRef.current) return;
    const latest = snapshot.entities[kind]?.find((record) => record.id === selectedId);
    if (latest) replaceDraft(clone(latest));
  }, [snapshot, kind, selectedId, isNew, recovery]);

  const filtered = useMemo(
    () =>
      records.filter((record) =>
        (record.name + " " + record.id).toLowerCase().includes(filter.toLowerCase())
      ),
    [records, filter]
  );

  const persisted = !isNew && selectedId ? records.find((record) => record.id === selectedId) : null;
  const dirty = useMemo(() => {
    if (!draft) return false;
    if (isNew) return true;
    return !persisted || JSON.stringify(draft) !== JSON.stringify(persisted);
  }, [draft, isNew, persisted]);
  dirtyRef.current = dirty;
  useDirtyGuard("entity:" + kind, dirty);

  useEffect(() => {
    if (!draft) return;
    if (!dirty) {
 if (recovery || recoveryRef.current) return;
      recoveryRef.current = null;
    clearRecovery(snapshot.root, kind);
      return;
    }
    const timer = window.setTimeout(() => {
      writeRecovery({
        version: 1,
        savedAt: new Date().toISOString(),
        root: snapshot.root,
        kind,
        id: draft.id || null,
        isNew,
        draft,
      });
    }, 650);
    return () => window.clearTimeout(timer);
  }, [draft, dirty, isNew, kind, recovery, snapshot.root]);

  const undo = () => {
    const current = draftRef.current;
    if (!current || saving) return;
    const previous = historyRef.current.undo(current);
    if (previous === undefined) return;
    draftRef.current = previous;
    setDraftState(previous);
    setHistoryTick((value) => value + 1);
  };

  const redo = () => {
    const current = draftRef.current;
    if (!current || saving) return;
    const next = historyRef.current.redo(current);
    if (next === undefined) return;
    draftRef.current = next;
    setDraftState(next);
    setHistoryTick((value) => value + 1);
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      const key = event.key.toLowerCase();
      if (key === "z" && !event.shiftKey) {
        event.preventDefault();
        undo();
      } else if (key === "y" || (key === "z" && event.shiftKey)) {
        event.preventDefault();
        redo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [saving, historyTick]);

  const canUndo = historyRef.current.canUndo();
  const canRedo = historyRef.current.canRedo();

  const leaveDraft = () => {
    recoveryRef.current = null;
    clearRecovery(snapshot.root, kind);
    setRecovery(null);
  };

  const select = (record: ProjectRecord) => {
    if (!isNew && record.id === selectedId) return;
    if (!confirmDiscardChanges("select another record")) return;
    leaveDraft();
    setSelectedId(record.id);
    replaceDraft(clone(record), true);
    setIsNew(false);
    setError(null);
    setIssues([]);
    setSelectedNode(null);
  };

  const startNew = () => {
    if (!confirmDiscardChanges("create another record")) return;
    leaveDraft();
    setSelectedId(null);
    replaceDraft(blankRecord(kind, snapshot), true);
    setIsNew(true);
    setError(null);
    setIssues([]);
    setSelectedNode(null);
  };

  const update = (key: string, value: unknown) => {
    applyDraft((current) => ({ ...current, [key]: value }), "field:" + key);
  };

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    setError(null);
    setIssues([]);
    try {
      const record = { ...draft };
      const next = await invoke<ProjectSnapshot>("entity.save", { kind, record });
      onSnapshot(next);
      setSelectedId(record.id);
      setIsNew(false);
      const saved = next.entities[kind]?.find((item) => item.id === record.id);
      replaceDraft(clone(saved || record), true);
      recoveryRef.current = null;
    clearRecovery(snapshot.root, kind);
      setRecovery(null);
      notify(KIND_SINGULAR[kind] + " saved");
    } catch (caught) {
      const apiError = caught as ApiError;
      setError(apiError.message);
      setIssues(apiError.data?.issues || []);
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!draft || isNew) return;
    if (
      !window.confirm(
        "Delete " + KIND_SINGULAR[kind] + " “" + draft.name + "”?\n\n" +
          "This removes the record from disk. Draft undo and autosave recovery cannot restore a deleted record."
      )
    )
      return;
    setSaving(true);
    setError(null);
    try {
      const next = await invoke<ProjectSnapshot>("entity.delete", { kind, id: draft.id });
      onSnapshot(next);
      const first = next.entities[kind]?.[0] || null;
      setSelectedId(first?.id || null);
      replaceDraft(first ? clone(first) : null, true);
      recoveryRef.current = null;
    clearRecovery(snapshot.root, kind);
      setRecovery(null);
      setIsNew(false);
      notify(KIND_SINGULAR[kind] + " deleted");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const fields = FIELDS[kind];
  const recordForFields = draft || {};
  const speakerIds = (snapshot.entities.characters || []).map((item) => item.id);

  return (
    <div className="workspace">
      <section className="list-panel">
        <div className="panel-head">
          <div>
            <h2>{KIND_SINGULAR[kind]}s</h2>
            <span className="muted">{records.length} authored</span>
          </div>
          <button className="button primary small" onClick={startNew}>New</button>
        </div>
        <input className="search" placeholder="Filter by name or id" value={filter} onChange={(event) => setFilter(event.target.value)} />
        <div className="record-list">
          {filtered.map((record) => (
            <button
              key={record.id}
              className={"record-item" + (record.id === selectedId ? " active" : "")}
              onClick={() => select(record)}
            >
              <span className="record-name">{record.name}</span>
              <span className="record-id">{record.id}</span>
            </button>
          ))}
          {!filtered.length && <p className="empty">No records yet. Create one to begin.</p>}
        </div>
      </section>

      <section className="editor-panel">
        {!draft ? (
          <div className="empty-editor">
            <h3>Select a {KIND_SINGULAR[kind].toLowerCase()}</h3>
            <p className="muted">Choose a record on the left, or create a new one.</p>
            <button className="button primary" onClick={startNew}>Create {KIND_SINGULAR[kind]}</button>
          </div>
        ) : (
          <>
            <div className="editor-head">
              <div>
                <h2>{isNew ? "New " + KIND_SINGULAR[kind] : draft.name}</h2>
                <span className="mono muted">{draft.id}</span>
              </div>
              <div className="actions">
                <button
                  className="button"
                  onClick={undo}
                  disabled={!canUndo || saving}
                  title="Undo (Ctrl+Z)"
                >
                  ↶ Undo
                </button>
                <button
                  className="button"
                  onClick={redo}
                  disabled={!canRedo || saving}
                  title="Redo (Ctrl+Y or Ctrl+Shift+Z)"
                >
                  ↷ Redo
                </button>
                {!isNew && <button className="button danger" onClick={remove} disabled={saving}>Delete</button>}
                <button className="button primary" onClick={save} disabled={saving}>
                  {saving ? "Saving…" : "Save"}
                </button>
              </div>
            </div>
            {recovery && (
              <div className="alert warning recovery-banner">
                <div>
                  <strong>Recovered unsaved changes</strong>
                  <p className="muted">
                    Autosaved {new Date(recovery.savedAt).toLocaleString()} after the editor
                    closed unexpectedly. Review the draft, then save it or discard the recovery.
                  </p>
                </div>
                <button
                  className="button small"
                  type="button"
                  onClick={() => {
                    recoveryRef.current = null;
    clearRecovery(snapshot.root, kind);
                    setRecovery(null);
                    const latest = selectedId
                      ? snapshot.entities[kind]?.find((item) => item.id === selectedId)
                      : null;
                    const fallback = latest || snapshot.entities[kind]?.[0] || null;
                    setSelectedId(fallback?.id || null);
                    replaceDraft(fallback ? clone(fallback) : null, true);
                    setIsNew(false);
                    setError(null);
                    setIssues([]);
                  }}
                >
                  Discard recovery
                </button>
              </div>
            )}
            {error && (
              <div className="alert error">
                <strong>{error}</strong>
                {issues.length > 0 && (
                  <ul>
                    {issues.map((issue, index) => (
                      <li key={index}>{issue.path}: {issue.message}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="form-grid">
              <label>ID
                <input
                  value={draft.id || ""}
                  disabled={!isNew}
                  onChange={(event) => update("id", event.target.value)}
                />
                <small>Stable identifier. It cannot change after creation.</small>
              </label>
              {fields.map((field) => (
                <label key={field.key} className={field.type === "textarea" || field.type === "json" ? "span-2" : ""}>
                  {field.type !== "checkbox" && field.label}
                  <FieldInput
                    field={field}
                    value={draft[field.key]}
                    record={recordForFields}
                    snapshot={snapshot}
                    disabled={false}
                    onChange={(value) => update(field.key, value)}
                  />
                  {field.help && <small>{field.help}</small>}
                </label>
              ))}
            </div>
            {kind === "schedules" && (
              <div className="form-section">
                <LogicEditor
                  mode="conditions"
                  value={draft.conditions || null}
                  snapshot={snapshot}
                  onChange={(conditions) => update("conditions", conditions)}
                />
              </div>
            )}
            {(kind === "events" || kind === "encounters" || kind === "actions") && (
              <div className="form-section">
                <LogicEditor
                  mode="conditions"
                  value={draft.conditions || null}
                  snapshot={snapshot}
                  onChange={(conditions) => update("conditions", conditions)}
                />
                <LogicEditor
                  mode="effects"
                  value={draft.effects || []}
                  snapshot={snapshot}
                  onChange={(effects) => update("effects", effects)}
                />
              </div>
            )}
            {kind === "endings" && (
              <div className="form-section">
                <LogicEditor
                  mode="conditions"
                  value={draft.conditions || null}
                  snapshot={snapshot}
                  onChange={(conditions) => update("conditions", conditions)}
                />
                <LogicEditor
                  mode="effects"
                  value={draft.effects || []}
                  snapshot={snapshot}
                  onChange={(effects) => update("effects", effects)}
                />
              </div>
            )}
            {kind === "scenes" && (
              <SceneTimeline
                scene={draft}
                snapshot={snapshot}
                onChange={(next) => applyDraft(next, "scene")}
              />
            )}
            {kind === "dialogues" && (
              <DialogueInspector
                record={draft}
                speakers={speakerIds}
                selected={selectedNode}
                snapshot={snapshot}
                onSelect={setSelectedNode}
                onChange={(record) => applyDraft(record, "dialogue")}
              />
            )}
          </>
        )}
      </section>
    </div>
  );
}
