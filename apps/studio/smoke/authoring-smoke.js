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
await waitFor(() => window.owvn && document.querySelector(".project-name"), "project shell", 30000);
const coreStatus = await window.owvn.coreStatus();
if (coreStatus.state !== "ready") throw new Error("core is not ready: " + JSON.stringify(coreStatus));
checks.push("core status ready");
const before = await window.owvn.invoke("project.snapshot");
const originalLineId = before.entities.dialogues.find((item) => item.id === "arrival")
  .nodes.find((item) => item.id === "n1").lineId || "";
checks.push("project opened: " + before.project.name);

const skip = await waitFor(() => document.querySelector(".skip-link"), "skip link");
skip.focus();
if (document.activeElement !== skip) throw new Error("skip link is not keyboard focusable");
if (!document.querySelector("#studio-main")) throw new Error("main workspace target is missing");
checks.push("keyboard skip link");

await clickText(".topbar-actions button", "New project");
const dialog = await waitFor(() => document.querySelector('[role="dialog"]'), "new project dialog");
if (dialog.getAttribute("aria-modal") !== "true") throw new Error("new project dialog is not modal");
window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
await waitFor(() => !document.querySelector('[role="dialog"]'), "new project dialog to close on Escape");
checks.push("dialog keyboard semantics");

for (const label of ["Overview", "Presentation", "Build & test", "Advanced"]) {
  await clickText(".nav-item", label);
  if (document.querySelector(".alert.error")) {
    throw new Error(label + " view reported an error: " + document.querySelector(".alert.error").textContent);
  }
  checks.push("view " + label);
}

await waitFor(() => document.querySelector(".advanced-layout"), "advanced layout");
await waitFor(() => document.querySelector(".file-item"), "advanced file list");
await clickText(".file-item", "custom/README.md");
const readme = await waitFor(() => {
  const editor = document.querySelector(".code-editor");
  return editor && editor.getAttribute("aria-label") === "Editing custom/README.md" ? editor : null;
}, "editable custom file");
setTextarea(readme, "# Custom scripts\n\nStage 6 smoke note.\n");
await waitFor(
  () => (document.querySelector(".code-foot")?.textContent || "").includes("unsaved changes"),
  "README dirty state"
);
await clickText(".code-actions button", "Save");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Saved custom/README.md"),
  "custom file save notice"
);
const savedReadme = await window.owvn.invoke("advanced.read", { path: "custom/README.md" });
if (savedReadme.text !== "# Custom scripts\n\nStage 6 smoke note.\n") {
  throw new Error("custom file edit did not persist");
}
checks.push("advanced custom file save");

await waitFor(
  () => {
    const button = textIncludes(".page-head button", "New custom file");
    return button && !button.disabled ? button : null;
  },
  "new custom file button enabled"
);
await clickText(".page-head button", "New custom file");
const newFile = await waitFor(() => document.querySelector(".new-file-row input"), "new custom file input");
setInput(newFile, "custom/stage6_smoke.rpy");
await clickText(".new-file-row button", "Create");
const customScript = await waitFor(() => {
  const editor = document.querySelector(".code-editor");
  return editor && editor.getAttribute("aria-label") === "Editing custom/stage6_smoke.rpy" ? editor : null;
}, "new custom script editor");
setTextarea(customScript, "label stage6_smoke:\n    return\n");
await waitFor(
  () => (document.querySelector(".code-foot")?.textContent || "").includes("unsaved changes"),
  "new script dirty state"
);
await clickText(".code-actions button", "Save");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Saved custom/stage6_smoke.rpy"),
  "new custom file save notice"
);
checks.push("advanced custom file create and save");

await waitFor(
  () => {
    const button = textIncludes(".code-actions button", "Check with Ren'Py");
    return button && !button.disabled ? button : null;
  },
  "Ren'Py check button enabled"
);
await clickText(".code-actions button", "Check with Ren'Py");
await waitFor(
  () => document.querySelector(".code-diagnostics") || document.querySelector(".alert.error"),
  "advanced Ren'Py check",
  90000
);
const checkError = document.querySelector(".alert.error");
if (checkError) throw new Error("Advanced check failed: " + checkError.textContent);
const checkPanel = document.querySelector(".code-diagnostics");
if (!checkPanel || !(checkPanel.textContent || "").includes("passed")) {
  throw new Error("Advanced check did not pass: " + (checkPanel?.textContent || ""));
}
checks.push("advanced Ren'Py check");

window.confirm = () => true;
await clickText(".code-actions button", "Delete");
await waitFor(
  () => (document.querySelector(".alert.ok")?.textContent || "").includes("Deleted custom/stage6_smoke.rpy"),
  "custom file delete notice"
);
const afterDelete = await window.owvn.invoke("advanced.files");
if (afterDelete.files.some((item) => item.path === "custom/stage6_smoke.rpy")) {
  throw new Error("deleted custom file is still listed");
}
checks.push("advanced custom file delete");

await clickText(".nav-item", "AI Writer");
const aiPage = await waitFor(() => document.querySelector(".ai-page"), "AI Writer view");
if (!aiPage.querySelector(".ai-grid") || !aiPage.querySelector(".ai-empty")) {
  throw new Error("AI Writer is missing its compose or review pane");
}
checks.push("view AI Writer");

const endpointInput = aiPage.querySelector(".ai-panel input");
if (!endpointInput) throw new Error("AI endpoint field is missing");
setInput(endpointInput, "http://127.0.0.1:9/v1");
await clickText(".ai-panel button", "Test connection");
await waitFor(
  () => (document.querySelector(".ai-connection strong")?.textContent || "").includes("Endpoint unavailable"),
  "AI endpoint failure",
  15000
);
checks.push("AI endpoint failure surfaced");

const missingToken = await window.owvn
  .invoke("ai.apply", { token: "ai_missing" })
  .then(() => null)
  .catch((error) => error);
if (!missingToken || !String(missingToken).includes("unknown or expired")) {
  throw new Error("AI apply did not reject an unknown token: " + String(missingToken));
}
checks.push("AI apply rejects unknown token");
const entityLabels = ["Characters", "Locations", "Variables", "Dialogues", "Scenes", "Events", "Endings", "Schedules", "Encounters", "Quests", "Items", "Relationships", "Sprites"];
for (const label of entityLabels) {
  await clickText(".nav-item", label);
  await waitFor(() => document.querySelector(".editor-panel"), label + " editor");
  if (document.querySelector(".alert.error")) {
    throw new Error(label + " view reported an error: " + document.querySelector(".alert.error").textContent);
  }
  checks.push("entity view " + label);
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
checks.push("recursive condition editor and save");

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
checks.push("localization lineId round trip");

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
checks.push("unsaved changes guard");
setInput(guardInput, lineId);
window.confirm = () => true;

const reopened = await window.owvn.invoke("project.open", { path: saved.root });
const reopenedArrival = reopened.entities.dialogues.find((item) => item.id === "arrival");
if (reopenedArrival.nodes.find((item) => item.id === "n1").lineId !== lineId) {
  throw new Error("lineId did not survive reopening the project");
}
checks.push("project reopen");

await clickText(".nav-item", "Build & test");
await clickText(".button-row button", "Audit project");
const auditBox = await waitFor(() => document.querySelector(".audit-box"), "project audit box", 30000);
if (!(auditBox.textContent || "").includes("Audit OK")) {
  throw new Error("project audit did not pass: " + (auditBox.textContent || ""));
}
checks.push("project audit");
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
checks.push("backup preview");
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
checks.push("backup restore round trip");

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
checks.push("search results grouped");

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
checks.push("refactor apply with backup");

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
checks.push("refactor undo restores the batch");

const catalog = await window.owvn.invoke("rpc.catalog");
if (catalog.protocolVersion !== 1 || !catalog.methods.some((item) => item.name === "project.audit")) {
  throw new Error("RPC catalog is missing the expected contract");
}
checks.push("rpc catalog");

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
  checks.push("rejects " + label);
}

const build = await window.owvn.invoke("project.compile", { includeTests: false });
if (!build.files || !build.output) throw new Error("compile returned no output");
checks.push("compile: " + build.files + " files");

return { ok: true, checks, lineId, output: build.output };
