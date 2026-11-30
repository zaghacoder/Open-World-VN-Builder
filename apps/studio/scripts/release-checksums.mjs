import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const studioRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const releaseRoot = path.join(studioRoot, "release");
if (!fs.existsSync(releaseRoot)) {
  console.error("No release directory found at " + releaseRoot);
  process.exit(1);
}

function walk(root) {
  const files = [];
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    const target = path.join(root, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === "win-unpacked") continue;
      files.push(...walk(target));
    } else if (entry.name !== "builder-debug.yml") {
      files.push(target);
    }
  }
  return files;
}

const files = walk(releaseRoot)
  .filter((file) => !file.endsWith("SHA256SUMS.txt") && !file.endsWith("release-manifest.json"))
  .sort();
const lines = [];
const manifest = [];
for (const file of files) {
  const digest = crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
  const relative = path.relative(releaseRoot, file).replaceAll("\\", "/");
  lines.push(digest + "  " + relative);
  manifest.push({ path: relative, bytes: fs.statSync(file).size, sha256: digest });
}
fs.writeFileSync(path.join(releaseRoot, "SHA256SUMS.txt"), lines.join("\n") + "\n", "utf8");
const packageJson = JSON.parse(fs.readFileSync(path.join(studioRoot, "package.json"), "utf8"));
const buildInfoPath = path.join(releaseRoot, "win-unpacked", "resources", "sidecar", "build-info.json");
const sidecar = fs.existsSync(buildInfoPath)
  ? JSON.parse(fs.readFileSync(buildInfoPath, "utf8"))
  : undefined;
const electronPackage = path.join(studioRoot, "node_modules", "electron", "package.json");
const electronVersion = fs.existsSync(electronPackage)
  ? JSON.parse(fs.readFileSync(electronPackage, "utf8")).version
  : undefined;
fs.writeFileSync(
  path.join(releaseRoot, "release-manifest.json"),
  JSON.stringify(
    {
      format: "owvn-release",
      formatVersion: 1,
      product: "Open World VN Builder",
      version: packageJson.version,
      platform: "win32",
      arch: "x64",
      electron: electronVersion,
      signed: false,
      createdAt: new Date().toISOString(),
      sidecar: sidecar
        ? {
            coreVersion: sidecar.coreVersion,
            python: sidecar.python,
            pyinstaller: sidecar.pyinstallerVersion,
            executableSha256: sidecar.executableSha256,
            files: sidecar.files,
            bytes: sidecar.bytes,
          }
        : undefined,
      files: manifest,
    },
    null,
    2
  ) + "\n",
  "utf8"
);
console.log(`Wrote checksums for ${manifest.length} release files`);
