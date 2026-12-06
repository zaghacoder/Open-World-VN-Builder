import { app, BrowserWindow, dialog, ipcMain, session, shell } from "electron";
import { spawn, spawnSync, type ChildProcessWithoutNullStreams } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

type Pending = {
  resolve: (value: unknown) => void;
  reject: (reason: Error) => void;
  timer: NodeJS.Timeout;
};

type CoreState = "starting" | "ready" | "stopped" | "error";
type CoreStatus = { state: CoreState; detail: string; attempt: number };
type CoreRuntime = {
  mode: "source" | "frozen";
  command: string;
  args: string[];
  cwd: string;
  env: NodeJS.ProcessEnv;
  root: string;
};

const CORE_START_TIMEOUT = 20_000;
const CORE_CALL_TIMEOUT = 60_000;
const CORE_MAX_RESTARTS = 5;
const CORE_LOG_LIMIT = 2 * 1024 * 1024;
const devMode = !app.isPackaged;
const selfTestPath = process.env.OWVN_SELF_TEST_RESULT || undefined;
const profileOverride = process.env.OWVN_USER_DATA_DIR;
if (profileOverride) {
  const resolved = path.resolve(profileOverride);
  fs.mkdirSync(resolved, { recursive: true });
  app.setPath("userData", resolved);
}

function startupLog(message: string): void {
  try {
    const file = path.join(app.getPath("userData"), "studio.log");
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.appendFileSync(file, new Date().toISOString() + " [main] " + message + "\n", "utf8");
  } catch {
    // Startup logging must never prevent the application from opening.
  }
}

startupLog(
  "boot packaged=" +
    app.isPackaged +
    " selfTest=" +
    Boolean(selfTestPath) +
    " profileOverride=" +
    Boolean(profileOverride) +
    " version=" +
    app.getVersion()
);

function callTimeout(method: string): number {
  if (method === "project.test") return 600_000;
  if (method === "project.lint") return 300_000;
  if (method === "project.compile" || method === "project.launch") return 180_000;
  return CORE_CALL_TIMEOUT;
}

class Sidecar {
  private child: ChildProcessWithoutNullStreams | null = null;
  private buffer = "";
  private pending = new Map<number, Pending>();
  private nextId = 1;
  private starting: Promise<void> | null = null;
  private ready = false;
  private stopping = false;
  private attempt = 0;
  private restartTimer: NodeJS.Timeout | null = null;
  private stabilityTimer: NodeJS.Timeout | null = null;
  private status: CoreStatus = { state: "starting", detail: "not started", attempt: 0 };

  constructor(private readonly runtime: CoreRuntime) {}

  coreExecutable(): string {
    return this.runtime.command;
  }

  runtimeMode(): "source" | "frozen" {
    return this.runtime.mode;
  }

  getStatus(): CoreStatus {
    return { ...this.status };
  }

  private log(message: string): void {
    console.log("[owvn-core] " + message);
    try {
      const file = path.join(app.getPath("userData"), "studio.log");
      fs.mkdirSync(path.dirname(file), { recursive: true });
      if (fs.existsSync(file) && fs.statSync(file).size > CORE_LOG_LIMIT) {
        fs.rmSync(file + ".1", { force: true });
        fs.renameSync(file, file + ".1");
      }
      fs.appendFileSync(file, new Date().toISOString() + " " + message + "\n", "utf8");
    } catch (error) {
      console.error("[owvn-core] log write failed", error);
    }
  }

  private setStatus(state: CoreState, detail: string): void {
    this.status = { state, detail, attempt: this.attempt };
    for (const window of BrowserWindow.getAllWindows()) {
      if (!window.isDestroyed()) window.webContents.send("owvn:core-status", this.status);
    }
  }

  private rejectPending(message: string): void {
    for (const pending of this.pending.values()) {
      clearTimeout(pending.timer);
      pending.reject(new Error(message));
    }
    this.pending.clear();
  }

  async start(): Promise<void> {
    if (this.stopping) throw new Error("OWVN core is stopping");
    if (this.child && this.ready) return;
    if (this.starting) return this.starting;
    if (this.restartTimer) {
      clearTimeout(this.restartTimer);
      this.restartTimer = null;
    }
    const start = this.launch().finally(() => {
      if (this.starting === start) this.starting = null;
    });
    this.starting = start;
    return start;
  }

  private async launch(): Promise<void> {
    if (this.stopping) throw new Error("OWVN core is stopping");
    if (this.attempt > 0) {
      const delay = Math.min(4_000, 250 * Math.pow(2, this.attempt - 1));
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
    if (this.stopping) throw new Error("OWVN core is stopping");
    this.setStatus("starting", this.attempt ? "restarting" : "starting");
    try {
      this.spawn();
      await this.request("app.info", {}, CORE_START_TIMEOUT);
      this.ready = true;
      this.armStabilityReset();
      this.setStatus("ready", "core ready");
      this.log("ready");
    } catch (error) {
      this.ready = false;
      this.clearStabilityTimer();
      this.attempt += 1;
      this.killChild();
      const message = error instanceof Error ? error.message : String(error);
      this.setStatus("error", message);
      this.log("start failed: " + message);
      throw error;
    }
  }

  private armStabilityReset(): void {
    this.clearStabilityTimer();
    this.stabilityTimer = setTimeout(() => {
      this.stabilityTimer = null;
      this.attempt = 0;
    }, 30_000);
  }

  private clearStabilityTimer(): void {
    if (this.stabilityTimer) {
      clearTimeout(this.stabilityTimer);
      this.stabilityTimer = null;
    }
  }

  private spawn(): void {
    const { command, args, cwd, env } = this.runtime;
    if (
      this.runtime.mode === "frozen" &&
      (!path.isAbsolute(command) || !fs.existsSync(command))
    ) {
      throw new Error(
        "Bundled OWVN core was not found at " +
          command +
          ". Reinstall Open World VN Builder or rebuild the sidecar."
      );
    }
    this.log("starting " + this.runtime.mode + " core: " + command);
    const child = spawn(command, args, {
      cwd,
      env,
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
    });
    this.child = child;
    this.buffer = "";
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => this.consume(chunk));
    child.stderr.setEncoding("utf8");
    child.stderr.on("data", (chunk: string) => {
      const text = chunk.trim();
      if (text) this.log("stderr " + text);
    });
    child.on("error", (error) => {
      if (this.child === child) {
        this.child = null;
        this.ready = false;
      }
      this.rejectPending("OWVN core failed to start: " + error.message);
      this.setStatus("error", error.message);
      this.log("spawn error: " + error.message);
    });
    child.on("exit", (code, signal) => {
      const wasReady = this.ready;
      this.clearStabilityTimer();
      if (this.child === child) {
        this.child = null;
        this.ready = false;
        this.buffer = "";
      }
      const reason = signal ? "signal " + signal : "exit " + String(code);
      this.rejectPending("OWVN core stopped (" + reason + ")");
      this.log("stopped (" + reason + ")");
      if (this.stopping) {
        this.setStatus("stopped", "core stopped");
        return;
      }
      this.setStatus("stopped", "core stopped; restarting");
      if (wasReady) {
        this.attempt += 1;
        this.scheduleRestart();
      }
    });
  }

  private scheduleRestart(): void {
    if (this.stopping || this.restartTimer) return;
    if (this.attempt > CORE_MAX_RESTARTS) {
      this.setStatus("error", "core stopped repeatedly; reopen the project or restart Studio");
      return;
    }
    const delay = Math.min(4_000, 250 * Math.pow(2, Math.max(0, this.attempt - 1)));
    this.restartTimer = setTimeout(() => {
      this.restartTimer = null;
      void this.start().catch(() => this.scheduleRestart());
    }, delay);
  }

  private consume(chunk: string): void {
    this.buffer += chunk;
    let index = this.buffer.indexOf("\n");
    while (index >= 0) {
      const line = this.buffer.slice(0, index).trim();
      this.buffer = this.buffer.slice(index + 1);
      if (line) this.receive(line);
      index = this.buffer.indexOf("\n");
    }
  }

  private receive(line: string): void {
    let message: any;
    try {
      message = JSON.parse(line);
    } catch {
      this.log("invalid response " + line);
      return;
    }
    const pending = this.pending.get(message.id);
    if (!pending) return;
    this.pending.delete(message.id);
    clearTimeout(pending.timer);
    if (message.error) {
      const error = new Error(message.error.message || "OWVN core error") as Error & {
        code?: number;
        data?: unknown;
      };
      error.code = message.error.code;
      error.data = message.error.data;
      pending.reject(error);
    } else {
      pending.resolve(message.result);
    }
  }

  private request(method: string, params: unknown, timeoutMs: number): Promise<any> {
    const child = this.child;
    if (!child) return Promise.reject(new Error("OWVN core is not running"));
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error("OWVN core timed out after " + Math.round(timeoutMs / 1000) + "s: " + method));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      try {
        child.stdin.write(
          JSON.stringify({ jsonrpc: "2.0", id, method, params: params ?? {} }) + "\n"
        );
      } catch (error) {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(error instanceof Error ? error : new Error(String(error)));
      }
    });
  }

  async call(method: string, params?: unknown): Promise<unknown> {
    await this.start();
    return this.request(method, params, callTimeout(method));
  }

  private killChild(): void {
    const child = this.child;
    this.child = null;
    this.ready = false;
    this.buffer = "";
    if (!child || child.exitCode !== null) return;
    if (process.platform === "win32" && child.pid) {
      // The sidecar may own Ren'Py lint/test child processes. Kill the tree so
      // closing Studio cannot leave an engine build running in the background.
      spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
        stdio: "ignore",
        windowsHide: true,
        timeout: 5_000,
      });
    }
    if (child.exitCode === null) child.kill();
  }

  stop(): void {
    this.stopping = true;
    if (this.restartTimer) {
      clearTimeout(this.restartTimer);
      this.restartTimer = null;
    }
    this.clearStabilityTimer();
    this.rejectPending("OWVN core stopped");
    this.killChild();
    this.setStatus("stopped", "core stopped");
  }
}

function resolveRepoRoot(): string {
  const candidates = [
    ...(devMode ? [process.env.OWVN_REPO_ROOT] : []),
    path.resolve(app.getAppPath(), "..", ".."),
    process.cwd(),
  ].filter(Boolean) as string[];
  for (const candidate of candidates) {
    if (fs.existsSync(path.join(candidate, "packages", "core", "src", "owvn_core"))) {
      return candidate;
    }
  }
  return candidates[0] ?? process.cwd();
}

function findDevelopmentPython(repoRoot: string): string {
  if (process.env.OWVN_PYTHON) return process.env.OWVN_PYTHON;
  const candidates = [
    path.join(repoRoot, ".venv", "Scripts", "python.exe"),
    path.join(repoRoot, ".venv", "bin", "python"),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return process.platform === "win32" ? "python" : "python3";
}

function resolveCoreRuntime(): CoreRuntime {
  if (!devMode) {
    const root = path.join(process.resourcesPath, "sidecar");
    const command = path.join(root, process.platform === "win32" ? "owvn-core.exe" : "owvn-core");
    const userData = app.getPath("userData");
    fs.mkdirSync(userData, { recursive: true });
    const env: NodeJS.ProcessEnv = {
      ...process.env,
      PYTHONIOENCODING: "utf-8",
      PYTHONNOUSERSITE: "1",
      PYTHONDONTWRITEBYTECODE: "1",
      OWVN_ROOT: process.resourcesPath,
    };
    for (const name of [
      "PYTHONPATH",
      "PYTHONHOME",
      "PYTHONSTARTUP",
      "PYTHONUSERBASE",
      "OWVN_PYTHON",
      "OWVN_REPO_ROOT",
    ]) {
      delete env[name];
    }
    return { mode: "frozen", command, args: [], cwd: userData, env, root };
  }

  const repoRoot = resolveRepoRoot();
  const env: NodeJS.ProcessEnv = { ...process.env, PYTHONIOENCODING: "utf-8" };
  const core = path.join(repoRoot, "packages", "core", "src");
  if (fs.existsSync(core)) {
    env.PYTHONPATH = env.PYTHONPATH ? core + path.delimiter + env.PYTHONPATH : core;
  }
  return {
    mode: "source",
    command: findDevelopmentPython(repoRoot),
    args: ["-m", "owvn_core.rpc"],
    cwd: repoRoot,
    env,
    root: repoRoot,
  };
}

app.disableHardwareAcceleration();

const runtime = resolveCoreRuntime();
const repoRoot = runtime.root;
const sidecar = new Sidecar(runtime);
let mainWindow: BrowserWindow | null = null;
let storageFlushTimer: ReturnType<typeof setInterval> | null = null;

async function createWindow(): Promise<void> {
  const window = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1100,
    minHeight: 720,
    backgroundColor: "#0d1117",
    title: "Open World VN Builder",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      backgroundThrottling: false,
    },
  });

  mainWindow = window;
  window.on("closed", () => {
    if (mainWindow === window) mainWindow = null;
  });
  window.webContents.on("console-message", (details) => {
    console.log("[renderer:" + details.level + "]", details.message);
  });
  window.webContents.on("did-fail-load", (_event, code, description, url) => {
    console.error("[studio] load failed", code, description, url);
  });
  window.webContents.on("render-process-gone", (_event, details) => {
    console.error("[studio] renderer process gone", JSON.stringify(details));
  });
  window.on("unresponsive", () => {
    console.error("[studio] window unresponsive");
  });

  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  window.webContents.on("will-navigate", (event) => event.preventDefault());
  window.webContents.on("will-redirect", (event) => event.preventDefault());

  const devUrl = devMode ? process.env.VITE_DEV_SERVER_URL : undefined;
  if (devUrl) {
    await window.loadURL(devUrl);
    window.webContents.openDevTools({ mode: "detach" });
  } else {
    await window.loadFile(path.join(app.getAppPath(), "dist", "index.html"));
  }

  const project = devMode ? process.env.OWVN_OPEN_PROJECT : undefined;
  if (project) {
    await window.webContents.executeJavaScript(
      "localStorage.setItem('owvn.lastProject', " + JSON.stringify(project) + ")"
    );
    await new Promise<void>((resolve) => {
      window.webContents.once("did-finish-load", () => resolve());
      window.webContents.reload();
    });
  }

  const resultPath = devMode ? process.env.OWVN_CAPTURE_RESULT : undefined;
  let captureFailed = false;
  const writeCaptureResult = (payload: Record<string, unknown>) => {
    if (!resultPath) return;
    try {
      fs.mkdirSync(path.dirname(resultPath), { recursive: true });
      fs.writeFileSync(resultPath, JSON.stringify(payload, null, 2) + "\n", "utf8");
    } catch (error) {
      console.error("[studio] could not write capture result", error);
    }
  };

  const script = devMode ? process.env.OWVN_CAPTURE_SCRIPT : undefined;
  if (script) {
    try {
      const source = fs.readFileSync(script, "utf8");
      console.log("[studio] capture script start");
      const result = await window.webContents.executeJavaScript(
        "(async () => { " + source + " })()"
      );
      console.log("[studio] capture script", JSON.stringify(result));
      writeCaptureResult({ ok: true, result });
    } catch (error) {
      captureFailed = true;
      console.error("[studio] capture script failed", error);
      writeCaptureResult({ ok: false, error: String(error) });
    }
  }

  const screenshot = devMode ? process.env.OWVN_SCREENSHOT : undefined;
  if (screenshot) {
    const delay = Number(process.env.OWVN_SCREENSHOT_DELAY || 3000);
    setTimeout(async () => {
      try {
        const probe = await window.webContents.executeJavaScript(
          "({text: document.body.innerText.slice(0, 300), root: document.querySelector('#root')?.childElementCount, size: [innerWidth, innerHeight]})"
        );
        console.log("[studio] page probe", JSON.stringify(probe));
        window.show();
        window.focus();
        window.webContents.invalidate();
        let png: Buffer | null = null;
        try {
          window.webContents.debugger.attach("1.3");
          await window.webContents.debugger.sendCommand("Page.enable");
          const shot = await window.webContents.debugger.sendCommand("Page.captureScreenshot", {
            format: "png",
            captureBeyondViewport: false,
          });
          png = Buffer.from(shot.data, "base64");
        } catch (error) {
          console.error("[studio] CDP capture failed", error);
        } finally {
          if (window.webContents.debugger.isAttached()) window.webContents.debugger.detach();
        }
        if (!png || png.length === 0) {
          const image = await window.webContents.capturePage();
          png = image.toPNG();
        }
        fs.mkdirSync(path.dirname(screenshot), { recursive: true });
        fs.writeFileSync(screenshot, png);
        console.log("[studio] screenshot written to " + screenshot + " (" + png.length + " bytes)");
        if (resultPath) {
          const previous = fs.existsSync(resultPath) ? JSON.parse(fs.readFileSync(resultPath, "utf8")) : {};
          writeCaptureResult({ ...previous, screenshot });
        }
      } catch (error) {
        captureFailed = true;
        console.error("[studio] screenshot failed", error);
        writeCaptureResult({ ok: false, error: String(error) });
      } finally {
        if (process.env.OWVN_CAPTURE_EXIT !== "0") {
          if (captureFailed) app.exit(2);
          else app.quit();
        }
      }
    }, delay);
  } else if (script && process.env.OWVN_CAPTURE_EXIT !== "0") {
    // Capture runs must not be held open by a renderer beforeunload prompt.
    sidecar.stop();
    if (captureFailed) app.exit(2);
    else app.exit(0);
  }
}

async function runSelfTest(resultPath: string): Promise<void> {
  const checks: string[] = [];
  const root = fs.mkdtempSync(path.join(app.getPath("temp"), "owvn-selftest-"));
  const result: Record<string, unknown> = {
    format: "owvn-packaged-selftest",
    formatVersion: 1,
    appVersion: app.getVersion(),
    packaged: app.isPackaged,
    runtimeMode: runtime.mode,
    core: runtime.command,
    resources: process.resourcesPath,
    electron: process.versions.electron,
    chrome: process.versions.chrome,
  };
  try {
    await createWindow();
    if (!mainWindow) throw new Error("Studio window was not created");
    checks.push("window created");
    const ui = await mainWindow.webContents.executeJavaScript(
      "({title: document.title, root: Boolean(document.querySelector(\"#root\")), text: document.body.innerText.length})"
    );
    if (!ui.root || !ui.text) throw new Error("Studio renderer did not mount");
    checks.push("renderer mounted");

    const info: any = await sidecar.call("app.info");
    if (!info || info.name !== "Open World VN Builder") throw new Error("Core handshake failed");
    checks.push("core handshake");

    const project = path.join(root, "project");
    const created: any = await sidecar.call("project.create", {
      path: project,
      name: "OWVN Self Test",
    });
    if (!created || !created.project || created.project.formatVersion !== 2) {
      throw new Error("Project creation returned an unexpected snapshot");
    }
    checks.push("project create");

    const reopened: any = await sidecar.call("project.open", { path: project });
    if (!reopened || reopened.project.id !== created.project.id) {
      throw new Error("Project reopen returned a different project");
    }
    checks.push("project reopen");

    const search: any = await sidecar.call("project.search", {
    query: "Self Test",
    kinds: ["project"],
  });
  if (!search || search.totalMatchCount < 1) {
    throw new Error("Project search returned no match for the project name");
  }
  checks.push("project search");

  const refactorPreview: any = await sidecar.call("project.refactor.preview", {
    query: "Self Test",
    replacement: "Cove Self Test",
    kinds: ["project"],
  });
  if (!refactorPreview || !refactorPreview.applicable || !refactorPreview.token) {
    throw new Error("Refactor preview was not applicable: " + JSON.stringify(refactorPreview));
  }
  checks.push("refactor preview");

  const refactorApplied: any = await sidecar.call("project.refactor.apply", {
    token: refactorPreview.token,
  });
  if (!refactorApplied || !String(refactorApplied.snapshot.project.name).includes("Cove")) {
    throw new Error("Refactor apply did not rewrite the project name");
  }
  if (!refactorApplied.backupName) throw new Error("Refactor apply returned no batch backup");
  checks.push("refactor apply");
  const refactorRestored: any = await sidecar.call("backup.restore", {
    name: refactorApplied.backupName,
  });
  if (!refactorRestored || refactorRestored.snapshot.project.name !== "OWVN Self Test") {
    throw new Error("Batch restore did not revert the refactor");
  }
  checks.push("refactor batch restore");

  const validation: any = await sidecar.call("project.validate");
    const errors = (validation.issues || []).filter((issue: any) => issue.severity === "error");
    if (errors.length) throw new Error("Starter project validation failed: " + JSON.stringify(errors));
    checks.push("project validate");

    const build: any = await sidecar.call("project.compile", { includeTests: true, force: true });
    if (!build || !build.output) throw new Error("Starter project did not compile");
    checks.push("project compile");

    const audit: any = await sidecar.call("project.audit");
    if (!audit || !Array.isArray(audit.issues)) throw new Error("Project audit returned no issues array");
    checks.push("project audit");

    result.ok = true;
    result.checks = checks;
    result.coreInfo = {
      version: info.version,
      protocolVersion: info.protocolVersion,
      python: info.python,
      platform: info.platform,
      frozen: runtime.mode === "frozen",
    };
    result.project = { id: created.project.id, contentVersion: created.project.contentVersion };
    result.build = { output: build.output, files: build.files };
  } catch (error) {
    result.ok = false;
    result.checks = checks;
    result.error = error instanceof Error ? error.message : String(error);
    result.stack = error instanceof Error ? error.stack : undefined;
  } finally {
    sidecar.stop();
    try {
      fs.rmSync(root, { recursive: true, force: true });
    } catch {
      // A temporary project can be left behind for diagnostics; never mask the test result.
    }
    try {
      fs.mkdirSync(path.dirname(resultPath), { recursive: true });
      fs.writeFileSync(resultPath, JSON.stringify(result, null, 2) + "\n", "utf8");
    } catch (error) {
      console.error("[studio] could not write self-test result", error);
    }
    app.exit(result.ok ? 0 : 1);
  }
}

const captureMode = devMode && Boolean(process.env.OWVN_CAPTURE_SCRIPT || process.env.OWVN_SCREENSHOT);
const primaryInstance = captureMode || Boolean(selfTestPath) || app.requestSingleInstanceLock();

if (!primaryInstance) {
  app.quit();
} else {
  const assertTrusted = (event: Electron.IpcMainInvokeEvent) => {
    if (
      !mainWindow ||
      mainWindow.isDestroyed() ||
      event.sender !== mainWindow.webContents ||
      event.senderFrame !== mainWindow.webContents.mainFrame
    ) {
      throw new Error("IPC request did not come from the Studio window");
    }
  };

  ipcMain.handle("owvn:invoke", async (event, method: string, params: unknown) => {
    assertTrusted(event);
    if (typeof method !== "string" || !/^[a-z][a-z0-9_.]{0,63}$/.test(method)) {
      throw new Error("Invalid core method");
    }
    return sidecar.call(method, params);
  });
  ipcMain.handle("owvn:core-status", (event) => {
    assertTrusted(event);
    return sidecar.getStatus();
  });
  ipcMain.handle("owvn:pick-file", async (event, title?: string, filters?: { name: string; extensions: string[] }[]) => {
    assertTrusted(event);
    const result = await dialog.showOpenDialog({
      title: title || "Choose a file",
      properties: ["openFile"],
      filters: filters?.length ? filters : undefined,
    });
    return result.canceled ? null : result.filePaths[0] ?? null;
  });
  ipcMain.handle("owvn:pick-folder", async (event, title?: string) => {
    assertTrusted(event);
    const result = await dialog.showOpenDialog({ title: title || "Choose a folder", properties: ["openDirectory"] });
    return result.canceled ? null : result.filePaths[0] ?? null;
  });
  ipcMain.handle("owvn:reveal", async (event, target: string) => {
    assertTrusted(event);
    if (typeof target === "string" && target && fs.existsSync(target)) shell.showItemInFolder(target);
  });
  ipcMain.handle("owvn:app-info", (event) => {
    assertTrusted(event);
    return {
      version: app.getVersion(),
      repoRoot,
      python: sidecar.coreExecutable(),
      mode: sidecar.runtimeMode(),
    };
  });

  app.on("second-instance", () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.show();
    mainWindow.focus();
  });

  app.whenReady().then(async () => {
    storageFlushTimer = setInterval(() => {
      try {
        session.defaultSession.flushStorageData();
      } catch {
        // Storage can be unavailable during shutdown; the next tick retries.
      }
    }, 2000);
    if (selfTestPath) {
      await runSelfTest(selfTestPath);
      return;
    }
    await createWindow();
    app.on("activate", async () => {
      if (BrowserWindow.getAllWindows().length === 0) await createWindow();
    });
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });
  app.on("before-quit", () => {
    if (storageFlushTimer) clearInterval(storageFlushTimer);
    storageFlushTimer = null;
    sidecar.stop();
  });
}
