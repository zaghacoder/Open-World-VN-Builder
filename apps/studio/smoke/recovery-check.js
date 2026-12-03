window.confirm = () => true;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const waitFor = async (predicate, label, timeout = 20000) => {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    const value = predicate();
    if (value) return value;
    await sleep(80);
  }
  throw new Error("Timed out waiting for " + label);
};
const clickText = async (selector, text) => {
  const element = await waitFor(
    () => [...document.querySelectorAll(selector)].find((item) => (item.textContent || "").includes(text)),
    text
  );
  element.click();
  await sleep(160);
  return element;
};
const checks = [];
await waitFor(() => window.owvn && document.querySelector(".project-name"), "project shell", 180000);
await clickText(".nav-item", "Dialogues");
const graphNode = await waitFor(() => document.querySelector('.react-flow__node[data-id="n1"]'), "dialogue graph", 60000);
graphNode.click();
await waitFor(() => document.querySelector(".node-inspector"), "node inspector", 60000);
const banner = await waitFor(() => document.querySelector(".recovery-banner"), "recovery banner", 60000);
if (!(banner.textContent || "").includes("Recovered unsaved changes")) {
  throw new Error("Recovery banner is missing its explanation: " + banner.textContent);
}
checks.push("crash recovery banner");
const restoredNode = await waitFor(() => document.querySelector('.react-flow__node[data-id="n1"]'), "restored graph node", 60000);
restoredNode.click();
await waitFor(() => document.querySelector(".node-inspector"), "restored node inspector", 60000);
const label = [...document.querySelectorAll(".node-inspector label")].find((item) =>
  (item.textContent || "").includes("Localization ID")
);
if (!label) throw new Error("Localization ID field is missing after recovery");
const input = label.querySelector("input");
if (input.value !== "recovered_smoke_line") {
 const fields = [...document.querySelectorAll(".node-inspector label")].map((item) => ({
 text: (item.textContent || "").trim().slice(0, 60),
 value: item.querySelector("input")?.value ?? item.querySelector("textarea")?.value ?? null,
 }));
 throw new Error("Recovered draft was not restored: " + JSON.stringify({ value: input.value, fields }));
}
checks.push("recovered draft restored");
await clickText(".editor-head button", "Save");
await waitFor(() => (document.querySelector(".toast")?.textContent || "").includes("Dialogue saved"), "save toast", 60000);
const snapshot = await window.owvn.invoke("project.snapshot");
const arrival = snapshot.entities.dialogues.find((item) => item.id === "arrival");
if (arrival.nodes.find((item) => item.id === "n1").lineId !== "recovered_smoke_line") {
  throw new Error("Recovered draft was not saved");
}
if (document.querySelector(".recovery-banner")) throw new Error("Recovery banner survived a successful save");
checks.push("recovered draft saved and cleared");
return { ok: true, checks };
