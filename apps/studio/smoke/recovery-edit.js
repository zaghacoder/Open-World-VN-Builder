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
const setInput = (input, value) => {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
};
await waitFor(() => window.owvn && document.querySelector(".project-name"), "project shell", 180000);
await clickText(".nav-item", "Dialogues");
const graphNode = await waitFor(() => document.querySelector('.react-flow__node[data-id="n1"]'), "dialogue graph", 60000);
graphNode.click();
await waitFor(() => document.querySelector(".node-inspector"), "node inspector", 60000);
const label = [...document.querySelectorAll(".node-inspector label")].find((item) =>
  (item.textContent || "").includes("Localization ID")
);
if (!label) throw new Error("Localization ID field is missing");
setInput(label.querySelector("input"), "recovered_smoke_line");
await sleep(3000);
await new Promise(() => {});
