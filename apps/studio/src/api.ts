import {
  ApiError,
  type AppInfo,
  type EntityKind,
  type ProjectSnapshot,
  type RefactorApply,
  type RefactorDiscard,
  type RefactorPreview,
  type SearchResult,
  type SearchScope,
} from "./types";

export type CoreStatus = {
  state: "starting" | "ready" | "stopped" | "error";
  detail: string;
  attempt: number;
};

declare global {
  interface Window {
    owvn: {
      invoke<T = unknown>(method: string, params?: unknown): Promise<T>;
      pickFolder(title?: string): Promise<string | null>;
      pickFile(
        title?: string,
        filters?: { name: string; extensions: string[] }[]
      ): Promise<string | null>;
      reveal(target: string): Promise<void>;
      appInfo(): Promise<{ version: string; repoRoot: string; python: string; mode: "source" | "frozen" }>;
      coreStatus(): Promise<CoreStatus>;
      onCoreStatus(listener: (status: CoreStatus) => void): () => void;
    };
  }
}

export async function invoke<T>(method: string, params?: unknown): Promise<T> {
  try {
    return await window.owvn.invoke<T>(method, params);
  } catch (error: any) {
    throw new ApiError(error?.message || "OWVN core error", error?.code, error?.data);
  }
}

export const openProject = (path: string) =>
  invoke<ProjectSnapshot>("project.open", { path });
export const createProject = (path: string, name: string) =>
  invoke<ProjectSnapshot>("project.create", { path, name });
export const refreshProject = () => invoke<ProjectSnapshot>("project.snapshot");
export type SearchPayload = {
  query: string;
  replacement?: string;
  caseSensitive?: boolean;
  wholeWord?: boolean;
  regex?: boolean;
  kinds?: SearchScope[];
  limit?: number;
};

export const searchProject = (options: SearchPayload) =>
  invoke<SearchResult>("project.search", options);

export const previewRefactor = (options: SearchPayload & { replacement: string }) =>
  invoke<RefactorPreview>("project.refactor.preview", options);

export const applyRefactor = (token: string) =>
  invoke<RefactorApply>("project.refactor.apply", { token });

export const discardRefactor = (token: string) =>
  invoke<RefactorDiscard>("project.refactor.discard", { token });

export type BackupRestore = {
  backup: string;
  restored: string[];
  recoverySnapshot: string;
  snapshot: ProjectSnapshot;
};

export const restoreBackup = (name: string) =>
  invoke<BackupRestore>("backup.restore", { name });

export const appInfo = () => invoke<AppInfo>("app.info");
export const pickFolder = (title?: string) => window.owvn.pickFolder(title);
export const pickFile = (
  title?: string,
  filters?: { name: string; extensions: string[] }[]
) => window.owvn.pickFile(title, filters);
export const reveal = (target: string) => window.owvn.reveal(target);
export const coreStatus = () => window.owvn.coreStatus();
export const onCoreStatus = (listener: (status: CoreStatus) => void) =>
  window.owvn.onCoreStatus(listener);
