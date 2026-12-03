import { useState } from "react";
import { applyRefactor, previewRefactor, restoreBackup, searchProject } from "../api";
import {
  SEARCH_SCOPE_LABELS,
  SEARCH_SCOPE_ORDER,
  type ApiError,
  type ProjectSnapshot,
  type RefactorPreview,
  type SearchResult,
  type SearchScope,
} from "../types";

type Batch = {
  backupName: string;
  query: string;
  replacement: string;
  contentVersion: number;
  files: string[];
  appliedAt: string;
};

const ALL_SCOPES = new Set<SearchScope>(SEARCH_SCOPE_ORDER);
const MATCH_LIMIT = 2000;

function messageOf(caught: unknown): string {
  return (caught as Error)?.message || "Search failed";
}

export default function SearchView({
  snapshot,
  onSnapshot,
  notify,
}: {
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
  notify: (message: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [replacement, setReplacement] = useState("");
  const [caseSensitive, setCaseSensitive] = useState(false);
  const [wholeWord, setWholeWord] = useState(false);
  const [regex, setRegex] = useState(false);
  const [kinds, setKinds] = useState<Set<SearchScope>>(() => new Set(ALL_SCOPES));
  const [result, setResult] = useState<SearchResult | null>(null);
  const [preview, setPreview] = useState<RefactorPreview | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [batches, setBatches] = useState<Batch[]>([]);

  const payload = () => ({
    query,
    caseSensitive,
    wholeWord,
    regex,
    kinds: [...kinds],
    limit: MATCH_LIMIT,
  });

  const resetMessages = () => {
    setError(null);
    setIssues([]);
    setMessage(null);
  };

  const runSearch = async () => {
    resetMessages();
    setPreview(null);
    setBusy("search");
    try {
      setResult(await searchProject(payload()));
    } catch (caught) {
      setResult(null);
      setError(messageOf(caught));
      setIssues((caught as ApiError).data?.issues?.map((item) => item.message) || []);
    } finally {
      setBusy(null);
    }
  };

  const makePreview = async () => {
    resetMessages();
    setBusy("preview");
    try {
      setPreview(
        await previewRefactor({
          ...payload(),
          replacement,
        })
      );
    } catch (caught) {
      setPreview(null);
      setError(messageOf(caught));
      setIssues((caught as ApiError).data?.issues?.map((item) => item.message) || []);
    } finally {
      setBusy(null);
    }
  };

  const apply = async () => {
    if (!preview?.token) return;
    if (
      !window.confirm(
        "Apply " +
          preview.replacementCount +
          " replacement(s) in " +
          preview.changedDocumentCount +
          " document(s)?\n\n" +
          "One backup is created and the whole batch becomes a single undo step."
      )
    )
      return;
    resetMessages();
    setBusy("apply");
    try {
      const applied = await applyRefactor(preview.token);
      onSnapshot(applied.snapshot);
      setResult(null);
      setPreview(null);
      setBatches((current) => [
        ...current,
        {
          backupName: applied.backupName || "",
          query: preview.query,
          replacement: preview.replacement,
          contentVersion: applied.contentVersion,
          files: applied.files,
          appliedAt: new Date().toISOString(),
        },
      ]);
      setMessage(
        "Applied " +
          applied.summary.replacementCount +
          " replacement(s) across " +
          applied.summary.changedDocumentCount +
          " document(s). Backup: " +
          (applied.backupName || "none") +
          "."
      );
      notify("Refactor applied");
    } catch (caught) {
      setError(messageOf(caught));
      setIssues((caught as ApiError).data?.issues?.map((item) => item.message) || []);
    } finally {
      setBusy(null);
    }
  };

  const undo = async () => {
    const last = batches[batches.length - 1];
    if (!last) return;
    if (!window.confirm("Undo the refactor “" + last.query + " → " + last.replacement + "”?"))
      return;
    resetMessages();
    setBusy("undo");
    try {
      const restored = await restoreBackup(last.backupName);
      onSnapshot(restored.snapshot);
      setBatches((current) => current.slice(0, -1));
      setResult(null);
      setPreview(null);
      setMessage("Undid one refactor batch. Files restored from " + last.backupName + ".");
      notify("Refactor undone");
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setBusy(null);
    }
  };

  const toggleKind = (kind: SearchScope) => {
    setKinds((current) => {
      const next = new Set(current);
      if (next.has(kind)) next.delete(kind);
      else next.add(kind);
      return next;
    });
  };

  return (
    <section className="panel search-panel">
      <div className="panel-head">
        <div>
          <h2>Search &amp; refactor</h2>
          <span className="muted">
            Search authored prose and localization, then apply one validated batch with a backup
          </span>
        </div>
        <span className="pill">{snapshot.summary.counts.dialogues + snapshot.summary.counts.scenes} authored documents</span>
      </div>

      <div className="search-form">
        <label className="field">
          <span>Find</span>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") void runSearch();
            }}
            placeholder="Harbor, @lineId, or a regular expression"
            spellCheck={false}
          />
        </label>
        <label className="field">
          <span>Replace with</span>
          <input
            value={replacement}
            onChange={(event) => setReplacement(event.target.value)}
            placeholder="Leave empty to delete matched text"
            spellCheck={false}
          />
        </label>
        <div className="search-options">
          <label className="check-row">
            <input
              type="checkbox"
              checked={caseSensitive}
              onChange={(event) => setCaseSensitive(event.target.checked)}
            />
            Case sensitive
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={wholeWord}
              onChange={(event) => setWholeWord(event.target.checked)}
            />
            Whole word
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={regex}
              onChange={(event) => setRegex(event.target.checked)}
            />
            Regular expression
          </label>
        </div>
        <div className="button-row">
          <button
            className="button"
            onClick={() => void runSearch()}
            disabled={Boolean(busy) || !query.trim() || kinds.size === 0}
          >
            {busy === "search" ? "Searching…" : "Search"}
          </button>
          <button
            className="button accent"
            onClick={() => void makePreview()}
            disabled={Boolean(busy) || !query.trim() || kinds.size === 0}
          >
            {busy === "preview" ? "Previewing…" : "Preview replacement"}
          </button>
        </div>
      </div>

      <div className="search-scope">
        <div className="scope-head">
          <span>Scope</span>
          <div className="button-row">
            <button className="button ghost small" onClick={() => setKinds(new Set(ALL_SCOPES))}>
              Select all
            </button>
            <button className="button ghost small" onClick={() => setKinds(new Set())}>
              Clear
            </button>
          </div>
        </div>
        <div className="kind-chips">
          {SEARCH_SCOPE_ORDER.map((kind) => (
            <button
              type="button"
              key={kind}
              className={"kind-chip " + (kinds.has(kind) ? "active" : "")}
              aria-pressed={kinds.has(kind)}
              onClick={() => toggleKind(kind)}
            >
              {SEARCH_SCOPE_LABELS[kind]}
            </button>
          ))}
        </div>
      </div>

      {error && <p className="alert error">{error}</p>}
      {issues.length > 0 && (
        <ul className="alert error">
          {issues.map((issue, index) => (
            <li key={index}>{issue}</li>
          ))}
        </ul>
      )}
      {message && <p className="alert ok">{message}</p>}

      {batches.length > 0 && (
        <div className="batch-strip">
          <div>
            <strong>{batches.length} refactor batch(es)</strong>
            <span className="muted">
              Each apply is one undoable entry.
            </span>
          </div>
          <button
            className="button small"
            onClick={() => void undo()}
            disabled={Boolean(busy)}
            title="Restore the pre-refactor files from the batch backup"
          >
            {busy === "undo" ? "Undoing…" : "Undo last refactor"}
          </button>
        </div>
      )}

      {result && !preview && (
        <div className="search-results" aria-live="polite">
          <div className="search-counts">
            <strong>{result.totalMatchCount} match(es)</strong>
            <span>{result.documentCount} document(s)</span>
            <span>{result.replaceableCount} replaceable</span>
            {result.truncated && <span className="bad-text">Showing first {result.limit}; narrow the query.</span>}
          </div>
          {result.documents.length === 0 ? (
            <p className="empty">No matches in the selected scope.</p>
          ) : (
            result.documents.map((document) => (
              <details className="match-group" key={document.document} open>
                <summary>
                  <span className="match-kind">{document.kindLabel}</span>
                  <strong>{document.name}</strong>
                  <span className="mono muted">{document.document}</span>
                  <span className="pill">{document.matches.length}</span>
                </summary>
                {document.matches.map((match, index) => (
                  <div className={"match-row" + (match.replaceable ? "" : " protected")} key={index}>
                    <div className="match-meta">
                      <code>{match.path}</code>
                      {match.lineId && <code className="muted">lineId {match.lineId}</code>}
                      {!match.replaceable && (
                        <span className="protected-badge" title={match.reason}>
                          🔒 {match.reason}
                        </span>
                      )}
                    </div>
                    <p className="match-text">
                      <span className="muted">{match.before}</span>
                      <mark>{match.match}</mark>
                      <span className="muted">{match.after}</span>
                    </p>
                  </div>
                ))}
              </details>
            ))
          )}
        </div>
      )}

      {preview && (
        <div className="refactor-preview" aria-live="polite">
          <div className="search-counts">
            <strong>{preview.replacementCount} replacement(s)</strong>
            <span>{preview.changedFieldCount} field(s)</span>
            <span>{preview.changedDocumentCount} document(s)</span>
            {preview.truncated && <span className="bad-text">Preview truncated; narrow the query.</span>}
          </div>
          {preview.issues.length > 0 && (
            <ul className="alert warning">
              {preview.issues.map((issue, index) => (
                <li key={index}>
                  {issue.severity.toUpperCase()} {issue.code}: {issue.message}
                </li>
              ))}
            </ul>
          )}
          {preview.changes.length === 0 ? (
            <p className="empty">No replaceable fields changed. Stable IDs, references, and generated files are never rewritten.</p>
          ) : (
            preview.changes.map((change, index) => (
              <div className="change-row" key={index}>
                <div className="change-head">
                  <span className="match-kind">{change.kindLabel}</span>
                  <strong>{change.name}</strong>
                  <code className="muted">{change.document}</code>
                  <span className="pill">{change.path}</span>
                </div>
                <p className="diff-line removed">− {change.before}</p>
                <p className="diff-line added">+ {change.after}</p>
              </div>
            ))
          )}
          <div className="button-row">
            <button
              className="button primary"
              onClick={() => void apply()}
              disabled={Boolean(busy) || !preview.applicable || !preview.token}
            >
              {busy === "apply" ? "Applying…" : "Apply " + preview.replacementCount + " replacement(s)"}
            </button>
            <button className="button" onClick={() => setPreview(null)} disabled={Boolean(busy)}>
              Back to results
            </button>
            <span className="muted small-note">
              IDs and references stay stable. Backup and validation run before any write.
            </span>
          </div>
        </div>
      )}
    </section>
  );
}
