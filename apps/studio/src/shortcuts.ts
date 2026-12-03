export type ShortcutSpec = { ctrl: boolean; meta: boolean; alt: boolean; shift: boolean; key: string };

export const DEFAULT_SHORTCUTS = { save: "Ctrl+S", quickOpen: "Ctrl+P", search: "Ctrl+Shift+F" };

export function parseShortcut(value: string): ShortcutSpec | null {
  const parts = value.split("+").map((part) => part.trim()).filter(Boolean);
  if (parts.length < 2) return null;
  const spec: ShortcutSpec = { ctrl: false, meta: false, alt: false, shift: false, key: "" };
  for (const part of parts) {
    const lower = part.toLowerCase();
    if (lower === "ctrl" || lower === "control") spec.ctrl = true;
    else if (lower === "cmd" || lower === "meta") spec.meta = true;
    else if (lower === "alt" || lower === "option") spec.alt = true;
    else if (lower === "shift") spec.shift = true;
    else if (!spec.key) spec.key = part;
    else return null;
  }
  return spec.key ? spec : null;
}

export function shortcutMatches(event: KeyboardEvent | { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean }, value: string): boolean {
  const spec = parseShortcut(value);
  if (!spec) return false;
  if (spec.key.toLowerCase() !== event.key.toLowerCase()) return false;
  if (spec.ctrl !== event.ctrlKey) return false;
  if (spec.meta !== event.metaKey) return false;
  if (spec.alt !== event.altKey) return false;
  if (spec.shift !== event.shiftKey) return false;
  return true;
}

export function shortcutHint(value: string): string {
  if (!parseShortcut(value)) return "invalid";
  return value;
}
