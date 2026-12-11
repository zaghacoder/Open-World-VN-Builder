// The harness deliberately trusts the throw-away smoke project, so destructive
// and custom-code confirmations resolve without opening native dialogs.
window.confirm = () => true;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const waitFor = async (predicate, label, timeout = 10000) => {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    const value = predicate();
    if (value) return value;
    await sleep(80);
  }
  throw new Error("Timed out waiting for " + label);
};

const textIncludes = (selector, text) =>
  [...document.querySelectorAll(selector)].find((element) => (element.textContent || "").includes(text));

const clickText = async (selector, text) => {
  const element = await waitFor(() => textIncludes(selector, text), text);
  element.click();
  await sleep(140);
  return element;
};

const clickEnabled = async (selector, text) => {
  const element = await waitFor(
    () => {
      const found = textIncludes(selector, text);
      return found && !found.disabled ? found : null;
    },
    text
  );
  element.click();
  await sleep(140);
  return element;
};

const setInput = (input, value) => {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
};

const setSelect = (select, value) => {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, "value").set;
  setter.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
};

const setTextarea = (input, value) => {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
};

const checks = [];
const mark = (label) => {
  checks.push(label);
  console.log("SMOKE " + label);
};
await waitFor(() => window.owvn && document.querySelector(".project-name"), "project shell", 30000);
const coreStatus = await window.owvn.coreStatus();
if (coreStatus.state !== "ready") throw new Error("core is not ready: " + JSON.stringify(coreStatus));
mark("core status ready");
const before = await window.owvn.invoke("project.snapshot");
const originalLineId = before.entities.dialogues.find((item) => item.id === "arrival")
  .nodes.find((item) => item.id === "n1").lineId || "";
mark("project opened: " + before.project.name);

const skip = await waitFor(() => document.querySelector(".skip-link"), "skip link");
skip.focus();
if (document.activeElement !== skip) throw new Error("skip link is not keyboard focusable");
if (!document.querySelector("#studio-main")) throw new Error("main workspace target is missing");
mark("keyboard skip link");

await clickText(".topbar-actions button", "New project");
const dialog = await waitFor(() => document.querySelector('[role="dialog"]'), "new project dialog");
if (dialog.getAttribute("aria-modal") !== "true") throw new Error("new project dialog is not modal");
window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
await waitFor(() => !document.querySelector('[role="dialog"]'), "new project dialog to close on Escape");
mark("dialog keyboard semantics");

for (const label of ["Overview", "Presentation", "Build & test", "Advanced"]) {
  await clickText(".nav-item", label);
  if (document.querySelector(".alert.error")) {
    throw new Error(label + " view reported an error: " + document.querySelector(".alert.error").textContent);
  }
  if (label === "Overview") {
    const dayCycle = [...document.querySelectorAll("label")].find((item) =>
      (item.textContent || "").includes("Enable day cycle")
    );
    if (!dayCycle?.querySelector("input")?.checked) {
      throw new Error("the enabled day cycle is not reflected in Overview");
    }
    if (!(document.body.textContent || "").includes("Stage 13 gameplay kernel")) {
      throw new Error("the gameplay kernel summary is missing from Overview");
    }
    mark("gameplay overview");
  }
  mark("view " + label);
}

const setMonaco = async (value, label) => {
  const textarea = await waitFor(
    () => document.querySelector(".monaco-editor textarea.inputarea"),
    label || "Monaco input"
  );
  textarea.focus();
  textarea.dispatchEvent(
    new KeyboardEvent("keydown", { key: "a", code: "KeyA", keyCode: 65, which: 65, ctrlKey: true, bubbles: true })
  );
  await sleep(200);
 document.execCommand("insertText", false, value);
};

const waitForEditor = (path, label) =>
  waitFor(
    () => document.querySelector('[aria-label="Editing ' + path + '"]'),
    label || "editor for " + path
  );

await waitFor(() => document.querySelector(".advanced-shell"), "advanced layout");
await waitFor(() => document.querySelector(".file-item"), "advanced file list");
await clickText(".file-item", "custom/README.md");
await waitForEditor("custom/README.md", "editable custom file");
await setMonaco("# Custom scripts\n\nStage 6 smoke note.\n", "README edit");
await waitFor(
  () => (document.querySelector(".editor-status")?.textContent || "").includes("unsaved changes"),
  "README dirty state"
);
await clickText(".editor-tools button", "Save");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Saved custom/README.md"),
  "custom file save notice"
);
const savedReadme = await window.owvn.invoke("advanced.read", { path: "custom/README.md" });
if (savedReadme.text !== "# Custom scripts\n\nStage 6 smoke note.\n") {
  throw new Error("custom file edit did not persist");
}
mark("advanced custom file save");

await setMonaco("# Custom scripts\n\nStage 12 change-set note.\n", "README change set edit");
await clickEnabled(".page-head button", "Review changes");
const diffModal = await waitFor(() => document.querySelector(".diff-modal"), "change preview modal");
if (!(diffModal.textContent || "").includes("Stage 12 change-set note")) {
  throw new Error("change preview did not include the edited text");
}
mark("advanced diff preview");
await clickEnabled(".diff-modal button", "Apply change set");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Applied"),
  "change set applied notice"
);
const appliedReadme = await window.owvn.invoke("advanced.read", { path: "custom/README.md" });
if (!appliedReadme.text.includes("Stage 12 change-set note")) {
  throw new Error("change set did not persist the edited text");
}
mark("advanced change set apply");

await clickEnabled(".page-head button", "Change history");
await waitFor(() => document.querySelector(".history-modal"), "change history modal");
const historyEntry = await waitFor(() => document.querySelector(".history-entry"), "change history entry");
historyEntry.click();
await waitFor(() => document.querySelector(".history-file"), "change history files");
await clickEnabled(".history-modal button", "Preview revert");
await waitFor(
  () => (document.querySelector(".modal-actions .button.danger:not([disabled])")),
  "revert preview"
);
await clickEnabled(".history-modal button", "Revert selected files");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Reverted selected change set"),
  "change set revert notice"
);
const revertedReadme = await window.owvn.invoke("advanced.read", { path: "custom/README.md" });
if (revertedReadme.text !== "# Custom scripts\n\nStage 6 smoke note.\n") {
  throw new Error("change set revert did not restore the previous text");
}
mark("advanced change set revert");

await waitFor(
  () => {
    const button = textIncludes(".page-head button", "New file");
    return button && !button.disabled ? button : null;
  },
  "new custom file button enabled"
);
await clickText(".page-head button", "New file");
const newFile = await waitFor(() => document.querySelector(".new-file-row input"), "new custom file input");
setInput(newFile, "custom/stage6_smoke.rpy");
await clickEnabled(".new-file-row button", "Create");
await sleep(1200);
if (!document.querySelector('[aria-label="Editing custom/stage6_smoke.rpy"]')) {
  throw new Error("create failed: " + (document.querySelector(".alert.error")?.textContent || "no error") + " row=" + !!document.querySelector(".new-file-row") + " files=" + [...document.querySelectorAll(".file-item")].map((item) => item.textContent).join("|"));
}
await waitForEditor("custom/stage6_smoke.rpy", "new custom script editor");
setMonaco("label stage6_smoke:\n    return\n", "new custom script edit");
await waitFor(
  () => (document.querySelector(".editor-status")?.textContent || "").includes("unsaved changes"),
  "new script dirty state"
);
await clickText(".editor-tools button", "Save");
await waitFor(
  () => (document.querySelector(".editor-status")?.textContent || "").includes("saved"),
  "new custom file saved status"
);
const savedCustom = await window.owvn.invoke("advanced.read", { path: "custom/stage6_smoke.rpy" });
if (!savedCustom.text.includes("label stage6_smoke:")) {
  throw new Error("new custom file save did not persist its text");
}
mark("advanced custom file create and save");

await clickEnabled(".editor-tools button", "Rename");
const renameInput = await waitFor(() => document.querySelector(".prompt-modal input"), "rename input");
setInput(renameInput, "custom/stage6_smoke_renamed.rpy");
await clickEnabled(".prompt-modal button", "Rename");
await sleep(1500);
if (!document.querySelector('[aria-label="Editing custom/stage6_smoke_renamed.rpy"]')) {
  throw new Error("rename failed: alert=" + (document.querySelector(".alert.error")?.textContent || "no error") + " modal=" + !!document.querySelector(".prompt-modal") + " label=" + (document.querySelector(".code-editor")?.getAttribute("aria-label") || "") + " files=" + [...document.querySelectorAll(".file-item")].map((item) => item.textContent).join("|"));
}
await waitForEditor("custom/stage6_smoke_renamed.rpy", "renamed custom script");
mark("advanced custom file rename");

await clickText(".editor-tools button", "Code search");
const codeSearch = await waitFor(() => document.querySelector(".search-side input"), "code search input");
setInput(codeSearch, "stage6_smoke");
await clickText(".search-side button", "Search");
const codeHits = await waitFor(() => document.querySelector(".search-hit"), "code search hits", 20000);
if (!(codeHits.textContent || "").includes("stage6_smoke")) {
  throw new Error("code search hit does not show the match");
}
mark("advanced code search");

await clickText(".editor-tools button", "Quick open");
await waitFor(() => document.querySelector(".quick-modal"), "quick open modal");
await clickText(".quick-modal button", "custom/README.md");
await waitForEditor("custom/README.md", "quick open target");
mark("advanced quick open");

await clickText(".editor-tools button", "Diagnostics");
await waitFor(() => document.querySelector(".diagnostics-panel"), "diagnostics panel", 30000);
await clickEnabled(".editor-tools button", "Ren'Py lint");
await waitFor(
 () => {
 const button = textIncludes(".editor-tools button", "Ren'Py lint");
 return button && !button.disabled ? button : null;
 },
 "lint completion",
 90000
);
if (document.querySelector(".alert.error")) {
  throw new Error("Advanced lint failed: " + document.querySelector(".alert.error").textContent);
}
mark("advanced diagnostics and lint");

await clickText(".side-tab", "files");
await clickText(".file-item", "custom/stage6_smoke_renamed.rpy");
await waitForEditor("custom/stage6_smoke_renamed.rpy", "custom script before delete");
 const deleteButton = [...document.querySelectorAll(".editor-tools button")].find((b) => b.textContent.includes("Delete"));
 const beforeDelete = { disabled: deleteButton?.disabled, status: document.querySelector(".editor-status")?.textContent || "", alert: document.querySelector(".alert.error")?.textContent || "" };
window.confirm = () => true;
await clickEnabled(".editor-tools button", "Delete");
await clickEnabled(".delete-modal button", "Delete file");
const deletedAt = Date.now();
let afterDelete = await window.owvn.invoke("advanced.files");
while (afterDelete.files.some((item) => item.path === "custom/stage6_smoke_renamed.rpy") && Date.now() - deletedAt < 12000) {
 await sleep(250);
 afterDelete = await window.owvn.invoke("advanced.files");
}
if (afterDelete.files.some((item) => item.path === "custom/stage6_smoke_renamed.rpy")) {
 throw new Error("deleted custom file is still listed: disabled=" + deleteButton?.disabled + " before=" + JSON.stringify(beforeDelete) + " alert=" + (document.querySelector(".alert.error")?.textContent || "no error"));
}
mark("advanced custom file delete");

await clickText(".nav-item", "AI Writer");
const aiPage = await waitFor(() => document.querySelector(".ai-page"), "AI Writer view");
if (!aiPage.querySelector(".ai-grid") || !aiPage.querySelector(".ai-empty")) {
  throw new Error("AI Writer is missing its compose or review pane");
}
mark("view AI Writer");

const endpointInput = aiPage.querySelector(".ai-panel input");
if (!endpointInput) throw new Error("AI endpoint field is missing");
setInput(endpointInput, "http://127.0.0.1:9/v1");
await clickText(".ai-panel button", "Test connection");
await waitFor(
  () => (document.querySelector(".ai-connection strong")?.textContent || "").includes("Endpoint unavailable"),
  "AI endpoint failure",
  15000
);
mark("AI endpoint failure surfaced");

const missingToken = await window.owvn
  .invoke("ai.apply", { token: "ai_missing" })
  .then(() => null)
  .catch((error) => error);
if (!missingToken || !String(missingToken).includes("unknown or expired")) {
  throw new Error("AI apply did not reject an unknown token: " + String(missingToken));
}
mark("AI apply rejects unknown token");
const entityLabels = ["Characters", "Locations", "Variables", "Dialogues", "Scenes", "Events", "Endings", "Schedules", "Encounters", "Actions", "Quests", "Items", "Evidence", "Relationships", "Sprites"];
for (const label of entityLabels) {
  await clickText(".nav-item", label);
  await waitFor(() => document.querySelector(".editor-panel"), label + " editor");
  if (document.querySelector(".alert.error")) {
    throw new Error(label + " view reported an error: " + document.querySelector(".alert.error").textContent);
  }
  mark("entity view " + label);
}

await clickText(".nav-item", "Events");
const conditionRoot = await waitFor(
  () => document.querySelector(".condition-group.root"),
  "recursive condition editor"
);
const operator = conditionRoot.querySelector('select[aria-label="Boolean operator"]');
if (!operator) throw new Error("condition group operator is missing");
setSelect(operator, "any");
await sleep(140);
const addGroup = [...document.querySelectorAll(".condition-group.root button")].find((button) =>
  (button.textContent || "").includes("+ Group")
);
if (!addGroup) throw new Error("nested condition group button is missing");
addGroup.click();
await waitFor(
  () => document.querySelectorAll(".condition-group").length >= 2,
  "nested condition group"
);
if (!document.querySelector('[aria-label^="All group at depth 2"]')) {
  throw new Error("nested group is missing its accessible depth label");
}
await clickText(".editor-head button", "Save");
await waitFor(
  () => (document.querySelector(".toast")?.textContent || "").includes("Event saved"),
  "event save toast"
);
const savedEvent = (await window.owvn.invoke("project.snapshot")).entities.events[0];
if (savedEvent.conditions.type !== "any" || savedEvent.conditions.children.length < 2) {
  throw new Error("recursive conditions did not persist: " + JSON.stringify(savedEvent.conditions));
}
mark("recursive condition editor and save");

await clickText(".nav-item", "Dialogues");
const graphNode = await waitFor(() => document.querySelector(".react-flow__node"), "dialogue graph");
graphNode.click();
await waitFor(() => document.querySelector(".node-inspector"), "node inspector");
const localizationLabel = [...document.querySelectorAll(".node-inspector label")].find((label) =>
  (label.textContent || "").includes("Localization ID")
);
if (!localizationLabel) throw new Error("Localization ID field is missing");
const input = localizationLabel.querySelector("input");
const lineId = "smoke_arrival_opening";
setInput(input, lineId);
await clickText(".editor-head button", "Save");
await waitFor(() => (document.querySelector(".toast")?.textContent || "").includes("Dialogue saved"), "save toast");
const saved = await window.owvn.invoke("project.snapshot");
const arrival = saved.entities.dialogues.find((item) => item.id === "arrival");
const node = arrival.nodes.find((item) => item.id === "n1");
if (node.lineId !== lineId) throw new Error("lineId did not persist: " + JSON.stringify(node));
if ("line_id" in node) throw new Error("snake_case line_id leaked into the UI record");
mark("localization lineId round trip");

const guardLabel = [...document.querySelectorAll(".node-inspector label")].find((label) =>
  (label.textContent || "").includes("Localization ID")
);
const guardInput = guardLabel && guardLabel.querySelector("input");
if (!guardInput) throw new Error("Localization ID input is missing for the guard check");
let guardPrompts = 0;
window.confirm = () => {
  guardPrompts += 1;
  return false;
};
setInput(guardInput, "smoke_unsaved_guard");
await clickText(".nav-item", "Overview");
if (!document.querySelector(".node-inspector")) {
  throw new Error("unsaved edit navigated away without confirmation");
}
if (guardPrompts !== 1) {
  throw new Error("expected one discard prompt, saw " + guardPrompts);
}
mark("unsaved changes guard");
setInput(guardInput, lineId);
window.confirm = () => true;

const reopened = await window.owvn.invoke("project.open", { path: saved.root });
const reopenedArrival = reopened.entities.dialogues.find((item) => item.id === "arrival");
if (reopenedArrival.nodes.find((item) => item.id === "n1").lineId !== lineId) {
  throw new Error("lineId did not survive reopening the project");
}
mark("project reopen");

await clickText(".nav-item", "Build & test");
await clickText(".button-row button", "Audit project");
const auditBox = await waitFor(() => document.querySelector(".audit-box"), "project audit box", 30000);
if (!(auditBox.textContent || "").includes("Audit OK")) {
  throw new Error("project audit did not pass: " + (auditBox.textContent || ""));
}
mark("project audit");
const backupItem = await waitFor(
  () => [...document.querySelectorAll(".backup-item")].find((item) =>
    (item.textContent || "").includes("content/dialogues/arrival.json")),
  "dialogue backup entry"
);
backupItem.open = true;
await sleep(100);
const previewButton = await waitFor(
  () => [...backupItem.querySelectorAll(".backup-preview button")].find((item) =>
    (item.textContent || "").includes("Preview changes")),
  "backup preview button"
);
previewButton.click();
const previewResult = await waitFor(
  () => backupItem.querySelector(".backup-preview-result"),
  "backup preview result",
  30000
);
if (!(previewResult.textContent || "").includes("update")) {
  throw new Error("backup preview did not report a change: " + (previewResult.textContent || ""));
}
mark("backup preview");
window.confirm = () => true;
const restoreButton = backupItem.querySelector("summary button");
if (!restoreButton) throw new Error("Backup restore button is missing");
restoreButton.click();
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Restored"),
  "backup restore notice"
);
const afterRestore = await window.owvn.invoke("project.snapshot");
const restoredArrival = afterRestore.entities.dialogues.find((item) => item.id === "arrival");
if ((restoredArrival.nodes.find((item) => item.id === "n1").lineId || "") !== originalLineId) {
  throw new Error("backup restore did not revert the dialogue lineId");
}
mark("backup restore round trip");

await waitFor(() => document.querySelector(".scenario-panel"), "scenario panel", 30000);
if (!document.querySelector(".scenario-panel .catalog-chip")) {
  throw new Error("scenario panel has no chips: " + (document.querySelector(".scenario-panel")?.textContent || ""));
}
const scenarioChip = await waitFor(
  () => textIncludes(".scenario-panel .catalog-chip", "fourteen-day loop"),
  "scenario chip",
  20000
);
scenarioChip.click();
await sleep(200);
await clickEnabled(".scenario-panel button", "Validate");
await waitFor(
  () => (document.querySelector(".scenario-panel .alert.ok")?.textContent || "").includes("52 steps"),
  "scenario validation notice",
  20000
);
const pathNote = await waitFor(
  () => {
    const shown = document.querySelector(".scenario-panel .editor-head strong")?.textContent || "";
    return shown.includes("fourteen-days.json") ? shown : null;
  },
  "selected scenario path",
  20000
);
mark("scenario editor loaded " + pathNote);
mark("scenario list and validation");

const originalSource = await window.owvn.invoke("scenario.source", { name: "fourteen-days" });
const originalText = originalSource.text;
if (!originalText.includes("\"steps\"")) {
  throw new Error("scenario editor did not load the selected file");
}
await waitFor(
  () => /\d+ step\(s\)/.test(document.querySelector(".scenario-panel .editor-head .small-note")?.textContent || ""),
  "scenario preview summary",
  20000
);
await waitFor(() => document.querySelector(".scenario-panel .step-list .step-row"), "step rows", 20000);
const rowCount = document.querySelectorAll(".scenario-panel .step-list .step-row").length;
if (rowCount !== 52) {
  throw new Error("step editor rendered " + rowCount + " rows instead of 52");
}
mark("scenario step editor rendered");

const stepsView = await window.owvn.invoke("scenario.steps", { name: "fourteen-days" });
const sleepIndex = stepsView.steps.findIndex((step) => step.type === "sleep");
const sleepLabel = stepsView.steps[sleepIndex].label;
const labelField = await waitFor(
  () => document.querySelector(".scenario-panel [aria-label=\"Step " + (sleepIndex + 1) + " label\"]"),
  "step label field",
  20000
);
setInput(labelField, sleepLabel + " (smoke)");
await waitFor(
  () => (document.querySelector(".scenario-panel .editor-head .small-note")?.textContent || "").includes("1 step(s) changed"),
  "scenario change count",
  20000
);
await waitFor(
  () => /label .*\u2192/.test(document.querySelector(".scenario-panel .scenario-edits")?.textContent || ""),
  "field-level diff",
  20000
);
mark("scenario field diff reported");

await clickEnabled(".scenario-panel .step-add .catalog-chip", "checkpoint");
await waitFor(
  () => document.querySelectorAll(".scenario-panel .step-list .step-row").length === 53,
  "added step row",
  20000
);
const added = document.querySelectorAll(".scenario-panel .step-list .step-row")[52];
added.querySelector(".step-actions button[title=\"Delete\"]").click();
await waitFor(
  () => document.querySelectorAll(".scenario-panel .step-list .step-row").length === 52,
  "removed step row",
  20000
);
mark("scenario step add and delete");

await clickEnabled(".scenario-panel .editor-head button", "Save scenario");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Saved scenarios/"),
  "scenario save notice",
  30000
);
const savedDoc = await window.owvn.invoke("scenario.source", { name: "fourteen-days" });
if (!savedDoc.text.includes("(smoke)")) {
  throw new Error("scenario save did not reach disk");
}
mark("scenario editor save");

await clickEnabled(".scenario-panel .scenario-modes button", "JSON");
const editor = await waitFor(() => document.querySelector(".scenario-panel .scenario-text"), "scenario JSON view", 20000);
if (!editor.value.includes("(smoke)")) {
  throw new Error("JSON view did not reflect the structured edit");
}
setTextarea(editor, originalText);
await waitFor(
  () => (document.querySelector(".scenario-panel .editor-head .small-note")?.textContent || "").includes("1 step(s) changed"),
  "scenario revert change count",
  20000
);
await clickEnabled(".scenario-panel .editor-head button", "Save scenario");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Saved scenarios/"),
  "scenario revert notice",
  30000
);
const restored = await window.owvn.invoke("scenario.source", { name: "fourteen-days" });
if (restored.text !== originalText) {
  throw new Error("scenario edit did not revert cleanly");
}
mark("scenario editor save and revert");

await clickText(".nav-item", "Search & refactor");
const searchForm = await waitFor(() => document.querySelector(".search-form"), "search form");
const searchInputs = searchForm.querySelectorAll("input");
setInput(searchInputs[0], "Harbor");
setInput(searchInputs[1], "");
await clickText(".search-form .button-row button", "Search");
const counts = await waitFor(() => document.querySelector(".search-counts"), "search counts", 20000);
if (!counts.textContent.includes("match(es)")) {
  throw new Error("search produced no counts: " + counts.textContent);
}
await waitFor(() => document.querySelector(".match-group"), "grouped search results");
if (!document.querySelector(".match-text mark")) throw new Error("search results have no highlighted match");
mark("search results grouped");

setInput(searchInputs[0], "Harbor");
setInput(searchInputs[1], "Cove");
await clickText(".search-form .button-row button", "Preview replacement");
const change = await waitFor(() => document.querySelector(".change-row"), "refactor preview", 20000);
if (!(change.textContent || "").includes("+")) throw new Error("preview has no diff lines");
if (![...document.querySelectorAll(".change-row")].some((row) => (row.textContent || "").includes("project.json"))) {
  throw new Error("refactor preview does not include the project document");
}
const applyButton = [...document.querySelectorAll(".refactor-preview button")].find((item) =>
  (item.textContent || "").includes("Apply")
);
if (!applyButton) throw new Error("Apply button is missing from the refactor preview");
applyButton.click();
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Applied"),
  "refactor applied notice",
  20000
);
if (!(document.querySelector(".alert.ok")?.textContent || "").includes("Backup:")) {
  throw new Error("refactor notice has no backup name");
}
await waitFor(() => document.querySelector(".batch-strip"), "refactor batch strip");
const refactored = await window.owvn.invoke("project.snapshot");
if (!refactored.project.name.includes("Cove")) {
  throw new Error("refactor did not rewrite the project name: " + refactored.project.name);
}
if (refactored.entities.scenes.find((item) => item.id === "harbor_night") === undefined) {
  throw new Error("refactor rewrote a stable scene ID");
}
mark("refactor apply with backup");

await clickText(".batch-strip button", "Undo last refactor");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Undid one refactor batch"),
  "refactor undo notice",
  20000
);
const undone = await window.owvn.invoke("project.snapshot");
if (!undone.project.name.includes("Harbor")) {
  throw new Error("undo did not restore the project name: " + undone.project.name);
}
await waitFor(() => !document.querySelector(".batch-strip"), "empty batch strip");
mark("refactor undo restores the batch");

const catalog = await window.owvn.invoke("rpc.catalog");
if (catalog.protocolVersion !== 1 || !catalog.methods.some((item) => item.name === "project.audit")) {
  throw new Error("RPC catalog is missing the expected contract");
}
mark("rpc catalog");

for (const [label, method, params] of [
  ["outside advanced path", "advanced.read", { path: "project.json" }],
  ["writable authored content", "advanced.write", { path: "content/characters/mara.json", text: "{}" }],
  ["unknown backup preview", "backup.preview", { name: "no-such-backup" }],
  ["missing project", "project.open", { path: before.root + "-does-not-exist" }],
]) {
  try {
    await window.owvn.invoke(method, params);
    throw new Error(label + " unexpectedly succeeded");
  } catch (error) {
    if (String(error).includes("unexpectedly succeeded")) throw error;
  }
  mark("rejects " + label);
}

const build = await window.owvn.invoke("project.compile", { includeTests: false });
if (!build.files || !build.output) throw new Error("compile returned no output");
mark("compile: " + build.files + " files");

return { ok: true, checks, lineId, output: build.output };