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

export interface SearchMatch {
  document: string;
  kind: EntityKind;
  kindLabel: string;
  id: string;
  name: string;
  path: string;
  field: string;
  value: string;
  match: string;
  start: number;
  end: number;
  before: string;
  after: string;
  lineId?: string | null;
  replaceable: boolean;
  reason: string;
  count?: number;
}

export interface SearchDocument {
  document: string;
  kind: EntityKind;
  kindLabel: string;
  id: string;
  name: string;
  matches: SearchMatch[];
}

export interface SearchResult {
  query: string;
  options: {
    query: string;
    replacement?: string | null;
    caseSensitive: boolean;
    wholeWord: boolean;
    regex: boolean;
    kinds: EntityKind[];
  };
  documents: SearchDocument[];
  documentCount: number;
  matchCount: number;
  totalMatchCount: number;
  replaceableCount: number;
  truncated: boolean;
  limit: number;
}

export interface RefactorChange {
  document: string;
  kind: EntityKind;
  kindLabel: string;
  id: string;
  name: string;
  path: string;
  field: string;
  lineId?: string | null;
  before: string;
  after: string;
  count: number;
}

export interface RefactorPreview {
  token: string | null;
  createdAt: string | null;
  query: string;
  options: SearchResult["options"];
  documents: SearchDocument[];
  documentCount: number;
  matchCount: number;
  totalMatchCount: number;
  replaceableCount: number;
  truncated: boolean;
  limit: number;
  replacement: string;
  changes: RefactorChange[];
  changedDocumentCount: number;
  replacementCount: number;
  changedFieldCount: number;
  applicable: boolean;
  issues: Issue[];
}

export interface RefactorApply {
  reason: string;
  files: string[];
  backup: string | null;
  backupName: string | null;
  contentVersion: number;
  changes: RefactorChange[];
  summary: {
    matchCount: number;
    replacementCount: number;
    changedFieldCount: number;
    changedDocumentCount: number;
  };
  snapshot: ProjectSnapshot;
}

export interface RefactorDiscard {
  discarded: boolean;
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

export type SearchScope = EntityKind | "project" | "theme" | "localization";

export const SEARCH_SCOPE_LABELS: Record<SearchScope, string> = {
  project: "Project",
  ...KIND_LABELS,
  theme: "Theme",
  localization: "Localization",
};

export const SEARCH_SCOPE_ORDER: SearchScope[] = [
  "project",
  ...KIND_ORDER,
  "theme",
  "localization",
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
