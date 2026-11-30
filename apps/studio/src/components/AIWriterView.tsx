import { useEffect, useMemo, useState } from "react";
import { invoke } from "../api";
import type { AIProposal, AIStatus, ProjectSnapshot } from "../types";

const BASE_KEY = "owvn.aiBaseUrl";
const MODEL_KEY = "owvn.aiModel";
const DEFAULT_BASE = "http://127.0.0.1:5001/v1";

type Connection = { ok: boolean; message: string; latencyMs?: number };

export default function AIWriterView({
  snapshot,
  onSnapshot,
  notify,
}: {
  snapshot: ProjectSnapshot;
  onSnapshot: (snapshot: ProjectSnapshot) => void;
  notify: (message: string) => void;
}) {
  const [baseUrl, setBaseUrl] = useState(() => localStorage.getItem(BASE_KEY) || DEFAULT_BASE);
  const [model, setModel] = useState(() => localStorage.getItem(MODEL_KEY) || "");
  const [apiKey, setApiKey] = useState("");
  const [temperature, setTemperature] = useState(0.7);
  const [maxTokens, setMaxTokens] = useState(900);
  const [models, setModels] = useState<string[]>([]);
  const [connection, setConnection] = useState<Connection | null>(null);
  const [checking, setChecking] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [title, setTitle] = useState("");
  const [proposal, setProposal] = useState<AIProposal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [applying, setApplying] = useState(false);
  const [discarding, setDiscarding] = useState(false);
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    localStorage.setItem(BASE_KEY, baseUrl);
  }, [baseUrl]);

  useEffect(() => {
    localStorage.setItem(MODEL_KEY, model);
  }, [model]);

  const provider = () => ({
    baseUrl: baseUrl.trim(),
    model: model.trim(),
    apiKey,
    temperature,
    maxTokens,
    timeout: 120,
  });

  const checkStatus = async () => {
    setChecking(true);
    setConnection(null);
    setError(null);
    try {
      const result = await invoke<AIStatus>("ai.status", { provider: provider() });
      setModels(Array.isArray(result.models) ? result.models : []);
      if (result.ok) {
        setConnection({
          ok: true,
          message: result.model ? "Connected · " + result.model : "Connected",
          latencyMs: result.latencyMs,
        });
        if (!model.trim() && result.model) setModel(result.model);
      } else {
        setConnection({ ok: false, message: result.error || "The endpoint did not answer." });
      }
    } catch (caught) {
      setConnection({ ok: false, message: (caught as Error).message });
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    setProposal(null);
    setConnection(null);
    setModels([]);
    setError(null);
    setNotice(null);
    void checkStatus();
  }, [snapshot.root]);

  useEffect(() => {
    if (proposal && proposal.contentVersion !== snapshot.project.contentVersion) {
      setProposal(null);
      setNotice("The project changed after this draft was generated. Generate a fresh draft.");
    }
  }, [snapshot.project.contentVersion, proposal]);

  const characterNames = useMemo(() => {
    const names: Record<string, string> = {};
    for (const character of snapshot.entities.characters) {
      names[String(character.id)] = String(character.name || character.id);
    }
    return names;
  }, [snapshot.entities.characters]);

  const generate = async () => {
    if (!prompt.trim()) {
      setError("Describe the dialogue you want before generating.");
      return;
    }
    setGenerating(true);
    setError(null);
    setNotice(null);
    setProposal(null);
    setShowRaw(false);
    try {
      const result = await invoke<AIProposal>("ai.propose", {
        operation: "dialogue.draft",
        prompt,
        title: title.trim() || null,
        provider: provider(),
      });
      setProposal(result);
      setNotice("Draft ready. Review it before writing anything to the project.");
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setGenerating(false);
    }
  };

  const applyDraft = async () => {
    if (!proposal) return;
    setApplying(true);
    setError(null);
    try {
      const result = await invoke<{ snapshot: ProjectSnapshot; targetId: string }>("ai.apply", {
        token: proposal.token,
      });
      onSnapshot(result.snapshot);
      notify("AI draft applied as dialogue " + result.targetId);
      setProposal(null);
      setNotice("Created dialogue " + result.targetId + ". Open Dialogues to wire it into a scene.");
    } catch (caught) {
      const message = (caught as Error).message;
      setError(message);
      if (message.toLowerCase().includes("stale") || message.toLowerCase().includes("expired")) {
        setProposal(null);
      }
    } finally {
      setApplying(false);
    }
  };

  const discardDraft = async () => {
    if (!proposal) return;
    setDiscarding(true);
    setError(null);
    try {
      await invoke("ai.discard", { token: proposal.token });
      setNotice("Draft discarded. The project was not changed.");
    } catch {
      // A discarded or expired token already has the intended effect.
    } finally {
      setProposal(null);
      setDiscarding(false);
    }
  };

  const sayNodes = proposal?.record.nodes.filter((node) => node.type === "say") || [];
  const lineCount = sayNodes.length;
  const busy = generating || applying || discarding;

  return (
    <div className="page ai-page">
      <div className="page-head">
        <div>
          <span className="eyebrow">Assistive authoring</span>
          <h1>AI Writer</h1>
          <p>
            Draft dialogue with a local OpenAI-compatible model. The core validates the result and
            stages it as a proposal; nothing is written until you review and apply it.
          </p>
        </div>
        <div className="ai-connection">
          <span className={"status-dot" + (!connection ? " idle" : connection.ok ? "" : " bad")} />
          <div>
            <strong>{checking ? "Checking endpoint" : connection ? (connection.ok ? "Endpoint ready" : "Endpoint unavailable") : "Not checked"}</strong>
            <span className="muted">{connection?.latencyMs !== undefined ? connection.latencyMs + " ms · " + (model || "model auto") : "Loopback or HTTPS"}</span>
          </div>
        </div>
      </div>

      <div className="ai-grid">
        <section className="panel ai-panel">
          <div className="panel-head">
            <div>
              <h2>Model</h2>
              <span className="muted">The model is user-supplied. No model is bundled.</span>
            </div>
            <button className="button small" onClick={() => void checkStatus()} disabled={checking || generating}>
              {checking ? "Testing…" : "Test connection"}
            </button>
          </div>

          <div className="form-grid compact">
            <label className="span-2">
              Endpoint
              <input
                value={baseUrl}
                onChange={(event) => setBaseUrl(event.target.value)}
                spellCheck={false}
                placeholder={DEFAULT_BASE}
              />
              <small>Loopback HTTP or remote HTTPS. The core appends /v1 when needed.</small>
            </label>
            <label>
              Model
              <input
                value={model}
                onChange={(event) => setModel(event.target.value)}
                list="ai-model-options"
                spellCheck={false}
                placeholder="Auto-detect"
              />
              <datalist id="ai-model-options">
                {models.map((item) => (
                  <option key={item} value={item} />
                ))}
              </datalist>
            </label>
            <label>
              API key
              <input
                type="password"
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                autoComplete="off"
                placeholder="Optional"
              />
              <small>Kept in memory only. OWVN_AI_API_KEY is read at request time.</small>
            </label>
          </div>

          {connection && (
            <div className={"alert " + (connection.ok ? "ok" : "error")}>
              {connection.ok ? connection.message : connection.message}
              {connection.ok && connection.latencyMs !== undefined ? " · " + connection.latencyMs + " ms" : ""}
            </div>
          )}

          <div className="form-section">
            <label>
              What should happen?
              <textarea
                rows={8}
                value={prompt}
                maxLength={4000}
                onChange={(event) => setPrompt(event.target.value)}
                placeholder="A tense exchange in the harbor at night. Mara has found a manifest that does not match the crates. End on a wary offer to help."
              />
              <small>{prompt.length} / 4000 characters</small>
            </label>
            <label>
              Working title <small>Optional; the model can suggest one.</small>
              <input value={title} maxLength={120} onChange={(event) => setTitle(event.target.value)} placeholder="The Mismatched Manifest" />
            </label>
            <details className="ai-advanced">
              <summary>Sampling</summary>
              <div className="form-grid compact">
                <label>
                  Temperature
                  <input
                    type="number"
                    min={0}
                    max={2}
                    step={0.1}
                    value={temperature}
                    onChange={(event) => setTemperature(Number(event.target.value))}
                  />
                </label>
                <label>
                  Max tokens
                  <input
                    type="number"
                    min={128}
                    max={2048}
                    step={64}
                    value={maxTokens}
                    onChange={(event) => setMaxTokens(Number(event.target.value))}
                  />
                </label>
              </div>
            </details>
          </div>

          <div className="button-row align-end">
            <button className="button primary" onClick={() => void generate()} disabled={busy || !prompt.trim()}>
              {generating ? "Generating…" : "Generate draft"}
            </button>
          </div>
          <p className="ai-footnote">
            The model receives compact project context, including character IDs. Unknown speakers
            become narration; malformed JSON and graph shapes are rejected by the core.
          </p>
        </section>

        <section className="panel ai-panel ai-result">
          <div className="panel-head">
            <div>
              <h2>Review</h2>
              <span className="muted">A proposal is not a project change.</span>
            </div>
            {proposal && <span className="pill">{lineCount} beats</span>}
          </div>

          {error && <div className="alert error">{error}</div>}
          {notice && <div className="alert ok">{notice}</div>}

          {generating && (
            <div className="ai-empty">
              <div className="ai-glyph">⌁</div>
              <strong>Drafting…</strong>
              <p>The local model is writing beats. The project is unchanged while it works.</p>
            </div>
          )}

          {!generating && !proposal && (
            <div className="ai-empty">
              <div className="ai-glyph">⌁</div>
              <strong>Nothing is written without approval</strong>
              <p>
                Generate a draft to see its beats, target ID, warnings, and the exact record that
                would be saved. Apply only after reviewing it.
              </p>
              <ul className="ai-rules">
                <li>One new dialogue record per draft.</li>
                <li>Unknown speakers become narration and are reported.</li>
                <li>Applying writes one file with a backup and bumps the content version.</li>
                <li>Stale proposals are rejected; generate again after other edits.</li>
              </ul>
            </div>
          )}

          {!generating && proposal && (
            <div className="ai-proposal">
              <div className="ai-proposal-head">
                <div>
                  <span className="eyebrow">Proposed dialogue</span>
                  <h2>{proposal.record.name}</h2>
                  <span className="mono muted">{proposal.targetId}</span>
                </div>
                <span className="pill">New</span>
              </div>
              <p className="ai-summary">{proposal.summary}</p>
              <div className="ai-meta mono">
                {proposal.provider.model || "model"} · {proposal.elapsedMs} ms
                {proposal.usage?.total_tokens !== undefined ? " · " + proposal.usage.total_tokens + " tokens" : ""}
              </div>

              {proposal.warnings.length > 0 && (
                <div className="alert error">
                  <strong>Review warnings</strong>
                  <ul>
                    {proposal.warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="ai-lines">
                {sayNodes.map((node, index) => (
                  <div className="ai-line" key={node.id}>
                    <span className="ai-line-index mono">{String(index + 1).padStart(2, "0")}</span>
                    <div>
                      <span className="ai-speaker">
                        {node.speaker ? characterNames[node.speaker] || node.speaker : "Narrator"}
                      </span>
                      <p>{node.text}</p>
                    </div>
                  </div>
                ))}
              </div>

              <button className="link-button" onClick={() => setShowRaw((value) => !value)}>
                {showRaw ? "Hide record JSON" : "Show record JSON"}
              </button>
              {showRaw && <pre className="ai-raw">{JSON.stringify(proposal.record, null, 2)}</pre>}

              <div className="ai-apply">
                <div>
                  <strong>Write this dialogue?</strong>
                  <span>A backup is created first. The scene graph is not modified.</span>
                </div>
                <div className="button-row">
                  <button className="button ghost" onClick={() => void discardDraft()} disabled={busy}>
                    {discarding ? "Discarding…" : "Discard"}
                  </button>
                  <button className="button accent" onClick={() => void applyDraft()} disabled={busy}>
                    {applying ? "Applying…" : "Apply dialogue"}
                  </button>
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
