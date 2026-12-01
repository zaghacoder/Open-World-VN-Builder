import type { EntityKind, ProjectRecord } from "./types";

export interface RecoveryEntry {
  version: 1;
  savedAt: string;
  root: string;
  kind: EntityKind;
  id: string | null;
  isNew: boolean;
  draft: ProjectRecord;
}

const PREFIX = "owvn.recovery.v1";

function key(root: string, kind: EntityKind): string {
  return PREFIX + ":" + encodeURIComponent(root) + ":" + kind;
}

export function writeRecovery(entry: RecoveryEntry): void {
  try {
    localStorage.setItem(key(entry.root, entry.kind), JSON.stringify(entry));
  } catch {
    // Recovery is best-effort; a full quota must never block editing.
  }
}

export function readRecovery(root: string, kind: EntityKind): RecoveryEntry | null {
  try {
    const raw = localStorage.getItem(key(root, kind));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as RecoveryEntry;
    if (
      parsed?.version !== 1 ||
      parsed.root !== root ||
      parsed.kind !== kind ||
      !parsed.draft ||
      !parsed.savedAt
    ) {
      localStorage.removeItem(key(root, kind));
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function clearRecovery(root: string, kind: EntityKind): void {
  try {
    localStorage.removeItem(key(root, kind));
  } catch {
    // Ignore storage failures.
  }
}
