import { contextBridge, ipcRenderer } from "electron";

type CoreStatus = { state: "starting" | "ready" | "stopped" | "error"; detail: string; attempt: number };

const api = {
  invoke: <T = unknown>(method: string, params?: unknown): Promise<T> =>
    ipcRenderer.invoke("owvn:invoke", method, params),
  pickFolder: (title?: string): Promise<string | null> =>
    ipcRenderer.invoke("owvn:pick-folder", title),
  pickFile: (
    title?: string,
    filters?: { name: string; extensions: string[] }[]
  ): Promise<string | null> => ipcRenderer.invoke("owvn:pick-file", title, filters),
  reveal: (target: string): Promise<void> => ipcRenderer.invoke("owvn:reveal", target),
  appInfo: (): Promise<{ version: string; repoRoot: string; python: string }> =>
    ipcRenderer.invoke("owvn:app-info"),
  coreStatus: (): Promise<CoreStatus> => ipcRenderer.invoke("owvn:core-status"),
  onCoreStatus: (listener: (status: CoreStatus) => void): (() => void) => {
    const handler = (_event: Electron.IpcRendererEvent, status: CoreStatus) => listener(status);
    ipcRenderer.on("owvn:core-status", handler);
    return () => ipcRenderer.removeListener("owvn:core-status", handler);
  },
};

contextBridge.exposeInMainWorld("owvn", api);

export type OWVNApi = typeof api;
