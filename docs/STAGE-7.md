# Stage 7 — AI-assisted authoring

**Status:** complete for the focused Stage 7 AI scope. Ren'Py target: 8.5.3.
The plugin host, content-pack import/export, and installer pipeline remain
deferred; this stage does not claim them.

## Goal

Let an author turn a short scene instruction into a project-aware dialogue
draft, inspect it, and choose whether to write it. The model is a drafting
aid, never an authority: the core owns the graph shape, validation, IDs,
staleness checks, and the only write step.

## What shipped

| Surface | Result |
| --- | --- |
| Provider | OpenAI-compatible `GET /v1/models` and `POST /v1/chat/completions`, stdlib HTTP only |
| Local model | Any loopback endpoint; tested with LFM2.5 2.6B coding-agent GGUF on KoboldCpp |
| Remote model | HTTPS only, API key in a request header, redirects refused |
| Context | Project summary, characters, selected variables/flags, existing dialogue ids, and a compact schema card |
| Output | 3–12 simple beats; the core builds `n1..nN`, links them, adds a terminating `end` node, and validates `Dialogue` |
| Review | Warnings for unknown speakers, canonical record, usage, elapsed time, raw JSON |
| Approval | In-memory proposal token, 15-minute TTL, 12-proposal cap, explicit Apply or Discard |
| Safety | Content-version staleness check, ID-collision refusal, backup-first record write, no automatic write |
| Studio | **AI Writer** view with connection test, model list, prompt/title, generation, preview, apply/discard |
| CLI | `owvn ai status` and `owvn ai draft` with optional `--apply` |
| RPC | `ai.status`, `ai.propose`, `ai.apply`, `ai.discard`; capability `ai-assisted-authoring` |

## Authoring flow

1. Start an OpenAI-compatible server. The default URL is
   `http://127.0.0.1:5001/v1`.
2. In **AI Writer**, test the connection. The model field is prefilled from
   `/v1/models`; choose another loaded model if needed.
3. Describe the scene. Keep requests concrete: who speaks, what changes, how
   the exchange ends.
4. Generate. Nothing is written. Review the beats, warnings, and raw JSON.
5. Apply the draft, or discard it. Apply writes one `dialogues/<id>.json`
   through the normal store path, so it participates in backups, validation,
   compilation, and later editing.
6. Wire the dialogue into a scene or ending with the existing Scene editor.
   Stage 7 deliberately does not invent scene links or choices.

Unknown speakers become narrator beats with a warning. The model may not
invent a character record, sprite, effect, variable, or target label.

## Provider contract

`ai.propose` accepts:

```json
{
  "operation": "dialogue.draft",
  "prompt": "Mara finds a manifest that does not match the crates.",
  "title": "The Mismatched Manifest",
  "provider": {
    "baseUrl": "http://127.0.0.1:5001/v1",
    "model": "",
    "apiKey": "",
    "temperature": 0.7,
    "maxTokens": 900,
    "timeout": 120
  }
}
```

- `baseUrl` is normalised to `/v1`; a trailing `/chat/completions` is removed.
- Loopback hosts may use HTTP. Every other host must use HTTPS. Credentials,
  query strings, and fragments are refused.
- A 2 MB response cap, a 4,000-character prompt cap, and a 5–300 second
  timeout bound the request.
- The key may be supplied by the caller or `OWVN_AI_API_KEY`. It is never
  returned, logged, or persisted.
- One malformed JSON reply is retried at a slightly lower temperature with a
  corrective turn. Network failures are not retried.

The model returns:

```json
{
  "title": "The Mismatched Manifest",
  "summary": "Mara finds a discrepancy in the cargo paperwork.",
  "beats": [
    {"speaker": "narrator", "text": "The pier is quiet."},
    {"speaker": "mara", "text": "These crates do not match the manifest."}
  ]
}
```

The core ignores any node ids, choices, effects, or extra graph structure the
model tries to add. Fenced JSON is accepted. Duplicate warnings are removed.

## Error contract

| Code | Meaning |
| --- | --- |
| `-32010` | Provider unreachable, timeout, HTTP failure, malformed output, or invalid draft |
| `-32011` | Unknown or expired proposal token |
| `-32012` | Proposal is stale because the project content version changed |

`ai.status` returns `ok: false` plus an error string for a transport failure,
so the UI can render a connection problem without treating it as a protocol
failure. `ai.discard` is idempotent and returns `{"discarded": false}` for an
unknown token.

## Local model example

The model is external and is not bundled. A typical CPU-only KoboldCpp setup:

```powershell
koboldcpp.exe --model C:\models\lfm2.5-2.6b-coding.gguf `
  --host 127.0.0.1 --port 5001 --contextsize 4096 --usecpu --threads 6
```

Then:

```powershell
owvn ai status --base-url http://127.0.0.1:5001/v1
owvn ai draft "examples/harbor" `
  --base-url http://127.0.0.1:5001/v1 `
  --prompt "A tense exchange at the harbor at night. Mara finds a cargo manifest that does not match the crates. End on a wary offer to help." `
  --title "The Mismatched Manifest"
```

Add `--apply` only after reviewing the JSON output. The 4,096-token local
context is enough for the compact context and a draft, but not for pasting a
whole project into the prompt.

## Verification

| Check | Result |
| --- | --- |
| `pytest tests/test_ai.py` | 14 passed |
| Full Python suite | 161 passed in 73.88s at Stage 7; 163 with readiness gates |
| Studio production build | TypeScript + Vite + Electron build pass |
| Electron smoke | 37 checks at Stage 7; 38 with the unsaved-change guard |
| Live local-model UI flow | endpoint ready, 7-beat proposal, apply once, dialogue present in snapshot |
| Real CLI flow | `ai draft --apply` created `night_ledger` with 7 nodes and passed `owvn validate` with zero issues |
| Real SDK | lint passes; all six generated suites pass |

> **Post-Stage-7 checkpoint:** the extra two Python tests are the release-fixture
> gate added before Stage 8; the extra smoke check is the unsaved-change guard.
> See `STAGE-8-READINESS.md`. The Stage 7 figures above remain the stage record.

## Residual limits

- The draft is a linear say chain plus `end`. It does not create choices,
  conditions, effects, sprites, audio, or translations.
- No streaming, tool calling, embeddings, retrieval, or prompt log. Context is
  a compact deterministic projection, not a search index.
- Proposal tokens are process-local. Restarting the core discards them; that is
  intentional.
- The Studio key is transient. A user who needs a persistent remote credential
  should set `OWVN_AI_API_KEY` before launching the Studio.
- Model quality varies. Small models can return malformed JSON or repeat
  themselves; the retry and validators bound the failure but do not make a
  weak model authoritative.
- Plugin host, content-pack import/export, and installer/signing are not part of
  this focused stage.
- Stage 8 readiness added unsaved-change guards, Electron hardening, Git/CI
  scaffolding, and release-fixture coverage. It did not add packaging or
  cross-platform support; see `STAGE-8-READINESS.md`.