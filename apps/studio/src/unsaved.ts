import { useEffect } from "react";

const dirtySources = new Map<string, boolean>();

export function setDirtySource(source: string, dirty: boolean): void {
  if (dirty) dirtySources.set(source, true);
  else dirtySources.delete(source);
}

export function hasUnsavedChanges(): boolean {
  return dirtySources.size > 0;
}

export function confirmDiscardChanges(action = "continue"): boolean {
  if (!hasUnsavedChanges()) return true;
  return window.confirm("You have unsaved changes. Discard them and " + action + "?");
}

export function useDirtyGuard(source: string, dirty: boolean): void {
  useEffect(() => {
    setDirtySource(source, dirty);
    return () => setDirtySource(source, false);
  }, [source, dirty]);
}

if (typeof window !== "undefined") {
  window.addEventListener("beforeunload", (event) => {
    if (!hasUnsavedChanges()) return;
    event.preventDefault();
    event.returnValue = "";
  });
}
