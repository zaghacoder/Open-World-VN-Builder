import { spawn, spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const studio = path.resolve(here, "..");
const root = path.resolve(studio, "..", "..");
const sample = path.join(root, "examples", "harbor");
const require = createRequire(import.meta.url);
const electron = require("electron");

if (!fs.existsSync(path.join(studio, "dist", "index.html"))) {
  console.error("Studio is not built. Run: npm run build");
  process.exit(1);
}
if (!fs.existsSync(path.join(studio, "dist-electron", "main.js"))) {
  console.error("Electron main is not built. Run: npm run build:electron");
  process.exit(1);
}

const runDir = fs.mkdtempSync(path.join(os.tmpdir(), "owvn-studio-smoke-"));
const project = path.join(runDir, "Harbor");
const resultPath = path.join(runDir, "capture.json");
const skip = new Set(["build", ".owvn", "localization", "__pycache__"]);
fs.cpSync(sample, project, {
  recursive: true,
  filter: (source) => !skip.has(path.basename(source)),
});

const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE;
delete env.OWVN_SCREENSHOT;
delete env.OWVN_SCREENSHOT_DELAY;
env.OWVN_OPEN_PROJECT = project;
env.OWVN_CAPTURE_SCRIPT = path.join(studio, "smoke", "authoring-smoke.js");
env.OWVN_CAPTURE_RESULT = resultPath;

const child = spawn(electron, [studio], { cwd: studio, env, stdio: "inherit" });
const stop = () => {
  if (process.platform === "win32" && child.pid) {
    spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  } else {
    child.kill();
  }
};
let timedOut = false;
const timer = setTimeout(() => {
  timedOut = true;
  stop();
}, 180000);

const code = await new Promise((resolve, reject) => {
  child.once("error", reject);
  child.once("exit", resolve);
});
clearTimeout(timer);
console.log("Electron smoke process exited with code " + String(code) + (timedOut ? " after timeout" : ""));

let result = null;
if (fs.existsSync(resultPath)) {
  try {
    result = JSON.parse(fs.readFileSync(resultPath, "utf8"));
  } catch (error) {
    console.error("Could not read smoke result:", error);
  }
}

if (timedOut || code !== 0 || !result || result.ok !== true) {
  console.error("Smoke failed. Captured:", JSON.stringify(result, null, 2));
  console.error("Temporary project kept at:", runDir);
  process.exitCode = 1;
} else {
  console.log("Studio smoke passed:");
  for (const check of result.result.checks) console.log("  - " + check);
  fs.rmSync(runDir, { recursive: true, force: true });
}
