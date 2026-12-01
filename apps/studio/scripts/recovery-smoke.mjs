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

const runDir = fs.mkdtempSync(path.join(os.tmpdir(), "owvn-recovery-smoke-"));
const project = path.join(runDir, "Recovery");
const skip = new Set(["build", ".owvn", "localization", "__pycache__"]);
fs.cpSync(sample, project, {
  recursive: true,
  filter: (source) => !skip.has(path.basename(source)),
});

const baseEnv = { ...process.env };
delete baseEnv.ELECTRON_RUN_AS_NODE;
delete baseEnv.OWVN_SCREENSHOT;
delete baseEnv.OWVN_SCREENSHOT_DELAY;
baseEnv.OWVN_OPEN_PROJECT = project;

const launch = (capture, resultPath) =>
  spawn(electron, [studio], {
    cwd: studio,
    env: {
      ...baseEnv,
      OWVN_CAPTURE_SCRIPT: path.join(studio, "smoke", capture),
      OWVN_CAPTURE_RESULT: resultPath,
    },
    stdio: "inherit",
  });

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const editResult = path.join(runDir, "edit.json");
const editing = launch("recovery-edit.js", editResult);
await sleep(14000);
spawnSync("taskkill", ["/pid", String(editing.pid), "/T", "/F"], { stdio: "ignore" });
await sleep(5000);

const checkResult = path.join(runDir, "check.json");
const checking = launch("recovery-check.js", checkResult);
let timedOut = false;
const timer = setTimeout(() => {
  timedOut = true;
  spawnSync("taskkill", ["/pid", String(checking.pid), "/T", "/F"], { stdio: "ignore" });
}, 60000);
const code = await new Promise((resolve, reject) => {
  checking.once("error", reject);
  checking.once("exit", resolve);
});
clearTimeout(timer);

let result = null;
if (fs.existsSync(checkResult)) {
  try {
    result = JSON.parse(fs.readFileSync(checkResult, "utf8"));
  } catch (error) {
    console.error("Could not read recovery result:", error);
  }
}
if (timedOut || code !== 0 || !result || result.ok !== true) {
  console.error("Recovery smoke failed. Captured:", JSON.stringify(result, null, 2));
  console.error("Temporary project kept at:", runDir);
  process.exitCode = 1;
} else {
  console.log("Crash recovery smoke passed:");
  for (const check of result.result.checks) console.log("  - " + check);
  fs.rmSync(runDir, { recursive: true, force: true });
}
