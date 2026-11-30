# ADR 0001: Extension contract before plugins

- Status: accepted for Stage 6.5; reaffirmed by Stage 7 AI authoring
- Date: 2026-11-29

## Context

Stage 7 is adding AI-assisted authoring; plugins and content-pack import/export
remain deferred. If those features integrate by importing `owvn_core` internals,
every refactor becomes a plugin break. The project already has a working stdio
JSON-RPC boundary, versioned project/record formats, ownership hashes on
generated files, and a read/write boundary for Advanced Mode. Those are better
foundations than the Python module layout. The Stage 7 AI methods use this same
contract and add only `ai-assisted-authoring` plus four additive methods.

## Decision

1. The public extension surface is the JSON-RPC catalog, its versioned
   capabilities, the exported JSON Schemas, and the documented authored file
   formats. Python modules remain internal.
2. Clients and plugins negotiate `protocolVersion` and capabilities from
   `app.info`/`rpc.catalog` before calling methods.
3. Additive methods and optional fields are compatible. A breaking change
   increments the protocol version and is documented in a stage note.
4. Plugins may write only through authoring RPC methods or under `custom/`.
   Generated `build/` files and authored `content/` records remain protected by
   ownership hashes and the Advanced Mode boundary.
5. A future plugin host may run extensions out of process and mediate them
   through this contract. The core will not load untrusted Python plugins
   in-process as part of Stage 7.
6. Extension-specific data must live in a documented namespace (for example a
   project metadata key or a custom file), not in undocumented fields that the
   compiler happens to preserve.

## Consequences

- Plugin work can start without stabilizing private class names.
- The core can refactor freely as long as the catalog and formats hold.
- Contract tests and the catalog must be updated with every public method.
- Some convenience APIs will need a small protocol wrapper instead of direct
   Python calls. That cost is intentional.

## Non-goals

- This ADR does not define the plugin package format, permissions, signing, or
  distribution. Those remain deferred beyond the focused Stage 7 AI scope.
- This ADR does not make every existing RPC method permanent. Deprecation still
  follows the versioning policy.
