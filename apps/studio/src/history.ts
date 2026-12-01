export type HistoryKind = "field" | "scene" | "dialogue" | "other";

/**
 * A small command transaction stack for editor drafts.
 *
 * Consecutive keystrokes in the same field are coalesced into one undo step.
 * Structural edits (scene graph, dialogue nodes) use a non-coalescing key so
 * each accepted change is independently reversible.
 */
export class DraftHistory<T> {
  private past: T[] = [];
  private future: T[] = [];
  private lastKey = "";
  private lastAt = 0;
  private limit: number;

  constructor(limit = 250) {
    this.limit = limit;
  }

  record(before: T, key: string, now = Date.now()): void {
    const coalesce = key.startsWith("field:") && key === this.lastKey && now - this.lastAt <= 700;
    this.lastKey = key;
    this.lastAt = now;
    if (coalesce) return;
    this.past.push(before);
    if (this.past.length > this.limit) this.past.shift();
    this.future = [];
  }

  undo(current: T): T | undefined {
    const previous = this.past.pop();
    if (previous === undefined) return undefined;
    this.future.push(current);
    this.lastKey = "";
    this.lastAt = 0;
    return previous;
  }

  redo(current: T): T | undefined {
    const next = this.future.pop();
    if (next === undefined) return undefined;
    this.past.push(current);
    this.lastKey = "";
    this.lastAt = 0;
    return next;
  }

  canUndo(): boolean {
    return this.past.length > 0;
  }

  canRedo(): boolean {
    return this.future.length > 0;
  }

  clear(): void {
    this.past = [];
    this.future = [];
    this.lastKey = "";
    this.lastAt = 0;
  }
}
