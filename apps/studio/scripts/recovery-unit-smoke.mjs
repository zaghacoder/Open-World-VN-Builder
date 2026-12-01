import fs from "node:fs";
import path from "node:path";
import ts from "typescript";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.resolve(here, "..", "src", "recovery.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText;
const moduleUrl = "data:text/javascript;base64," + Buffer.from(compiled).toString("base64");

const store = new Map();
globalThis.localStorage = {
  getItem: (key) => (store.has(key) ? store.get(key) : null),
  setItem: (key, value) => store.set(key, String(value)),
  removeItem: (key) => store.delete(key),
};
const { writeRecovery, readRecovery, clearRecovery } = await import(moduleUrl);

const entry = {
  version: 1,
  savedAt: "2026-12-01T00:00:00.000Z",
  root: "D:/Projects/Tidecross",
  kind: "dialogues",
  id: "opening",
  isNew: false,
  draft: { id: "opening", name: "Opening" },
};
writeRecovery(entry);
const restored = readRecovery(entry.root, entry.kind);
if (!restored || restored.draft.name !== "Opening") throw new Error("recovery round trip failed");
if (readRecovery("D:/Projects/Other", entry.kind)) throw new Error("recovery leaked across projects");
clearRecovery(entry.root, entry.kind);
if (readRecovery(entry.root, entry.kind)) throw new Error("clearRecovery left an entry");

writeRecovery({ ...entry, version: 2 });
if (readRecovery(entry.root, entry.kind)) throw new Error("invalid version was accepted");
if (store.size !== 0) throw new Error("invalid entry was not removed");

globalThis.localStorage = {
  getItem: () => null,
  setItem: () => { throw new Error("quota"); },
  removeItem: () => { throw new Error("quota"); },
};
writeRecovery(entry);
console.log("Recovery unit smoke passed: round trip, isolation, invalidation, quota safety");
