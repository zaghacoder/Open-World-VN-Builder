import { spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const studioRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(studioRoot, "..", "..");
const buildRoot = path.join(studioRoot, "build");
const distRoot = path.join(buildRoot, "sidecar-dist");
const workRoot = path.join(buildRoot, "pyinstaller");
const outputRoot = path.join(studioRoot, "resources", "sidecar");
const entry = path.join(repoRoot, "packaging", "sidecar_entry.py");

function pythonExecutable() {
  if (process.env.OWVN_PYTHON) return process.env.OWVN_PYTHON;
  const candidates = process.platform === "win32"
    ? [path.join(repoRoot, ".venv", "Scripts", "python.exe")]
    : [path.join(repoRoot, ".venv", "bin", "python")];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return process.platform === "win32" ? "python" : "python3";
}

const python = pythonExecutable();
const probe = spawnSync(python, ["-c", "import sys, PyInstaller, owvn_core; print(PyInstaller.__version__); print(owvn_core.__version__); print(sys.version.split()[0])"], { encoding: "utf8" });
if (probe.status !== 0) {
  console.error("PyInstaller or owvn_core is unavailable. Install the build tools first:");
  console.error("  ./.venv/Scripts/python.exe -m pip install -r requirements-build.lock");
  console.error((probe.stderr || "").trim());
  process.exit(1);
}
const [pyinstallerVersion, coreVersion, pythonVersion] = probe.stdout.trim().split(/\r?\n/);

fs.rmSync(distRoot, { recursive: true, force: true });
fs.rmSync(outputRoot, { recursive: true, force: true });
fs.mkdirSync(buildRoot, { recursive: true });
fs.mkdirSync(outputRoot, { recursive: true });

console.log(`Building frozen sidecar with PyInstaller ${pyinstallerVersion} (Python ${pythonVersion})`);
const build = spawnSync(
  python,
  [
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--console",
    "--log-level", "WARN",
    "--name", "owvn-core",
    "--distpath", distRoot,
    "--workpath", workRoot,
    "--specpath", buildRoot,
    entry,
  ],
  { stdio: "inherit", cwd: repoRoot }
);
if (build.status !== 0) {
  console.error("PyInstaller build failed");
  process.exit(build.status || 1);
}

const builtRoot = path.join(distRoot, "owvn-core");
if (!fs.existsSync(path.join(builtRoot, "owvn-core.exe")) && !fs.existsSync(path.join(builtRoot, "owvn-core"))) {
  console.error(`Expected frozen executable under ${builtRoot}`);
  process.exit(1);
}
fs.cpSync(builtRoot, outputRoot, { recursive: true });

const executable = path.join(outputRoot, process.platform === "win32" ? "owvn-core.exe" : "owvn-core");
const handshake = spawnSync(executable, [], {
  input: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "app.info", params: {} }) + "\n",
  encoding: "utf8",
  timeout: 30_000,
  windowsHide: true,
});
if (handshake.status !== 0) {
  console.error("Frozen sidecar handshake failed");
  console.error(handshake.stderr || "");
  process.exit(1);
}
let info;
try {
  info = JSON.parse(handshake.stdout.trim().split(/\r?\n/)[0]);
} catch (error) {
  console.error("Frozen sidecar returned invalid JSON: " + String(error));
  console.error(handshake.stdout);
  process.exit(1);
}
if (!info.result || info.result.name !== "Open World VN Builder") {
  console.error("Frozen sidecar handshake returned an unexpected result");
  console.error(JSON.stringify(info));
  process.exit(1);
}

function walk(root) {
  const files = [];
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    const target = path.join(root, entry.name);
    if (entry.isDirectory()) files.push(...walk(target));
    else files.push(target);
  }
  return files;
}

const files = walk(outputRoot);
const bytes = files.reduce((total, file) => total + fs.statSync(file).size, 0);
const digest = crypto.createHash("sha256").update(fs.readFileSync(executable)).digest("hex");
const buildInfo = {
  format: "owvn-sidecar-build",
  formatVersion: 1,
  coreVersion,
  pyinstallerVersion,
  python: pythonVersion,
  node: process.version,
  platform: process.platform,
  arch: process.arch,
  executable: path.basename(executable),
  executableSha256: digest,
  files: files.length,
  bytes,
  builtAt: new Date().toISOString(),
};
fs.writeFileSync(path.join(outputRoot, "build-info.json"), JSON.stringify(buildInfo, null, 2) + "\n", "utf8");
console.log(`Frozen sidecar ready: ${files.length} files, ${(bytes / 1024 / 1024).toFixed(1)} MiB`);
console.log(`  ${executable}`);
console.log(`  sha256 ${digest}`);
