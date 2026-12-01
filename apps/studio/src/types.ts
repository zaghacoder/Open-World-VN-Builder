export type EntityKind =
  | "characters"
  | "locations"
  | "variables"
  | "dialogues"
  | "scenes"
  | "events"
  | "endings"
  | "schedules"
  | "encounters"
  | "quests"
  | "items"
  | "relationships"
  | "sprites";

export type ProjectRecord = Record<string, any>;

export interface Issue {
  severity: "error" | "warning";
  code: string;
  message: string;
  path: string;
}

export interface ThemeRecord {
  format?: string;
  formatVersion?: number;
  name: string;
  menuBackground?: string | null;
  colors: Record<string, string>;
  typography: Record<string, any>;
  motion: Record<string, any>;
  audio: Record<string, any>;
  accessibility: Record<string, any>;
}

export interface AssetRecord {
  id: string;
  name: string;
  kind: "image" | "audio" | "font" | "other";
  path: string;
  sha256: string;
  size: number;
  mime: string;
  width?: number | null;
  height?: number | null;
  tags: string[];
  description: string;
  importedAt?: string;
}

export interface AssetRegistry {
  format?: string;
  formatVersion?: number;
  assets: AssetRecord[];
}

export interface ProjectSnapshot {
  root: string;
  project: ProjectRecord;
  theme: ThemeRecord;
  assets: AssetRegistry;
  summary: {
    id: string;
    name: string;
    contentVersion: number;
    startDialogue: string;
    startScene?: string | null;
    startLocation?: string | null;
    clock?: { day: number; weekday: string; minute: number };
    startingMoney?: number;
    engine: { name: string; version: string };
    themeName: string;
    counts: Record<EntityKind, number>;
    assets: { total: number; images: number; audio: number; fonts: number };
    customCode: string[];
    translations?: Array<{ language: string; lineCount: number; translatedCount: number }>;
    warnings: string[];
  };
  issues: Issue[];
  entities: Record<EntityKind, ProjectRecord[]>;
}

export interface AIProviderSettings {
  baseUrl: string;
  model: string;
  apiKey: string;
  temperature: number;
  maxTokens: number;
  timeout: number;
}

export interface AIStatus {
  ok: boolean;
  baseUrl: string;
  model: string;
  models: string[];
  latencyMs?: number;
  error?: string;
}

export interface AIBeat {
  speaker: string | null;
  text: string;
}

export interface AIDialogueRecord {
  id: string;
  name: string;
  description?: string;
  tags?: string[];
  entry: string;
  nodes: Array<{ id: string; type: string; speaker?: string | null; text?: string; next?: string | null }>;
}

export interface AIProposal {
  token: string;
  operation: "dialogue.draft";
  kind: "dialogues";
  action: "create";
  targetId: string;
  record: AIDialogueRecord;
  summary: string;
  outline: AIBeat[];
  warnings: string[];
  provider: { baseUrl: string; model: string; temperature: number; maxTokens: number };
  usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number } | null;
  elapsedMs: number;
  createdAt: string;
  projectId: string;
  contentVersion: number;
}

export interface AppInfo {
  name: string;
  version: string;
  python: string;
  platform: string;
  methods: string[];
}

export const KIND_LABELS: Record<EntityKind, string> = {
  characters: "Characters",
  locations: "Locations",
  variables: "Variables",
  dialogues: "Dialogues",
  scenes: "Scenes",
  events: "Events",
  endings: "Endings",
  schedules: "Schedules",
  encounters: "Encounters",
  quests: "Quests",
  items: "Items",
  relationships: "Relationships",
  sprites: "Sprites",
};

export const KIND_SINGULAR: Record<EntityKind, string> = {
  characters: "Character",
  locations: "Location",
  variables: "Variable",
  dialogues: "Dialogue",
  scenes: "Scene",
  events: "Event",
  endings: "Ending",
  schedules: "Schedule",
  encounters: "Encounter",
  quests: "Quest",
  items: "Item",
  relationships: "Relationship",
  sprites: "Sprite",
};

export const KIND_ORDER: EntityKind[] = [
  "characters",
  "locations",
  "variables",
  "dialogues",
  "scenes",
  "events",
  "endings",
  "schedules",
  "encounters",
  "quests",
  "items",
  "relationships",
  "sprites",
];

export class ApiError extends Error {
  code?: number;
  data?: { issues?: Issue[] } & Record<string, unknown>;

  constructor(message: string, code?: number, data?: any) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.data = data;
  }
}
