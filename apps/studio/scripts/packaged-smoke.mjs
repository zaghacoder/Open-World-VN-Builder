import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const studioRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const executable =
  process.env.OWVN_EXE ||
  path.join(
    studioRoot,
    "release",
    "win-unpacked",
    process.platform === "win32" ? "OpenWorldVNBuilder.exe" : "OpenWorldVNBuilder"
  );
if (!fs.existsSync(executable)) {
  console.error("Packaged Studio was not found at " + executable);
  console.error("Run `npm run pack` first.");
  process.exit(1);
}

const temp = fs.mkdtempSync(path.join(os.tmpdir(), "owvn-packaged-smoke-"));
const resultPath = path.join(temp, "result.json");
const userData = path.join(temp, "user-data");
fs.mkdirSync(userData, { recursive: true });

const environment = {
  ...process.env,
  OWVN_SELF_TEST_RESULT: resultPath,
  OWVN_USER_DATA_DIR: userData,
};
delete environment.ELECTRON_RUN_AS_NODE;
const child = spawn(executable, [], {
  stdio: ["ignore", "pipe", "pipe"],
  windowsHide: true,
  env: environment,
});
let stdout = "";
let stderr = "";
child.stdout.setEncoding("utf8");
child.stderr.setEncoding("utf8");
child.stdout.on("data", (chunk) => { stdout += chunk; });
child.stderr.on("data", (chunk) => { stderr += chunk; });

const timeout = setTimeout(() => {
  console.error("Packaged self-test timed out after 120s");
  child.kill();
  process.exitCode = 1;
}, 120_000);

child.on("error", (error) => {
  clearTimeout(timeout);
  console.error("Could not launch packaged Studio: " + error.message);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  clearTimeout(timeout);
  let result;
  try {
    result = JSON.parse(fs.readFileSync(resultPath, "utf8"));
  } catch (error) {
    console.error("Packaged self-test did not write a result");
    console.error("exit=" + String(code) + " signal=" + String(signal));
    if (stdout.trim()) console.error("stdout:\n" + stdout.trim());
    if (stderr.trim()) console.error("stderr:\n" + stderr.trim());
    process.exit(1);
  }
  if (!result.ok) {
    console.error("Packaged self-test failed: " + (result.error || "unknown error"));
    console.error(JSON.stringify(result, null, 2));
    process.exit(1);
  }
  const expected = [
    "window created",
    "renderer mounted",
    "core handshake",
    "project create",
    "project reopen",
    "project search",
    "refactor preview",
    "refactor apply",
    "refactor batch restore",
    "project validate",
    "project compile",
    "project audit",
  ];
  const missing = expected.filter((check) => !(result.checks || []).includes(check));
  if (missing.length || !result.packaged || result.runtimeMode !== "frozen" || !result.coreInfo?.frozen) {
    console.error("Packaged self-test result is incomplete: " + JSON.stringify({ missing, packaged: result.packaged, runtimeMode: result.runtimeMode, frozen: result.coreInfo?.frozen }));
    console.error(JSON.stringify(result, null, 2));
    process.exit(1);
  }
  console.log("Packaged self-test passed:");
  for (const check of result.checks || []) console.log("  - " + check);
  console.log("  core: " + result.core);
  console.log("  mode: " + result.runtimeMode + ", packaged: " + result.packaged);
  console.log("  electron: " + result.electron + ", python: " + result.coreInfo?.python);
  console.log("  project: " + result.project?.id + " (content v" + result.project?.contentVersion + ")");
  const logPath = path.join(userData, "studio.log");
  if (!fs.existsSync(logPath)) {
    console.error("Packaged Studio did not write its startup log at " + logPath);
    process.exit(1);
  }
  const startupLog = fs.readFileSync(logPath, "utf8");
  if (!startupLog.includes("boot packaged=true") || !startupLog.includes("frozen")) {
    console.error("Startup log is missing packaged/frozen diagnostics:\n" + startupLog);
    process.exit(1);
  }
  console.log("  startup log: " + logPath);
  fs.rmSync(temp, { recursive: true, force: true });
  process.exit(code === 0 ? 0 : 1);
});
