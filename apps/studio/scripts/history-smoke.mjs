import fs from "node:fs";
import path from "node:path";
import ts from "typescript";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const sourcePath = path.resolve(here, "..", "src", "history.ts");
const source = fs.readFileSync(sourcePath, "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText;
const moduleUrl = "data:text/javascript;base64," + Buffer.from(compiled).toString("base64");
const { DraftHistory } = await import(moduleUrl);

const history = new DraftHistory(250);
let value = 0;
for (let index = 1; index <= 100; index += 1) {
  history.record(value, "scene", index * 1000);
  value = index;
}
if (value !== 100) throw new Error("expected 100 edits");
for (let index = 99; index >= 0; index -= 1) {
  const previous = history.undo(value);
  if (previous !== index) throw new Error("undo mismatch at " + index + ": " + previous);
  value = previous;
}
if (history.canUndo()) throw new Error("history still has past entries after 100 undos");
for (let index = 1; index <= 100; index += 1) {
  const next = history.redo(value);
  if (next !== index) throw new Error("redo mismatch at " + index + ": " + next);
  value = next;
}
if (history.canRedo()) throw new Error("history still has future entries after 100 redos");

const coalesced = new DraftHistory(10);
coalesced.record(0, "field:text", 1000);
coalesced.record(1, "field:text", 1200);
if (coalesced.undo(2) !== 0) throw new Error("field edits were not coalesced");
if (coalesced.canUndo()) throw new Error("coalesced edit produced two undo steps");

const bounded = new DraftHistory(3);
for (let index = 0; index < 10; index += 1) bounded.record(index, "scene", index * 1000);
let depth = 0;
while (bounded.canUndo()) {
  bounded.undo(0);
  depth += 1;
}
if (depth !== 3) throw new Error("history limit failed: " + depth);
console.log("History smoke passed: 100 undo/redo, coalescing, limit 3");
