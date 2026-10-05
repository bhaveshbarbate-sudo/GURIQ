# GURIQ

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).

## GURIQ Development Workflow (execution-first)

GURIQ development is execution-first. When implementation is authorized:

1. **Inspect enough to understand the change.** Use `graphify query` / `graphify explain` for prior research context, then read the specific files involved. Do not restart completed architecture research.
2. **Make the change.** Edit or create the files. Do not re-plan completed architecture.
3. **Run verification.** Run the relevant tests, lint, and build. Fix failures.
4. **Continue.** Move to the next dependent step automatically.

### Architecture lock

The finalized Phase 1 architecture is already approved. Do not reopen architecture unless implementation reveals a genuine contradiction or impossible constraint.

If a real contradiction is discovered:
- identify it
- explain the exact conflict
- make the minimum safe correction
- continue implementation

### Multi-agent development

Use multi-agent workstreams where useful. Recommended separation:

- DATABASE / ALEMBIC / RLS
- BACKEND / API
- SEED / HASHING / TESTING
- FRONTEND

Do not parallelize conflicting writes. One lead/integration agent owns final consistency.

### Hooks are checks, not reasons to stop

The Fact-Forcing Gate (`pre:edit-write:gateguard-fact-force`) and the graphify read guard (`Read|Glob` -> `graphify hook-guard read --strict`) are checks, not abandonment signals.

- Present the requested facts once, then retry the same operation. The gate clears on retry.
- The graphify read guard fires once per session; after one `graphify query` has oriented you, raw file reads are allowed.
- If a hook is genuinely blocking legitimate work, disable only that hook id via `ECC_DISABLED_HOOKS` (e.g. `ECC_DISABLED_HOOKS=pre:edit-write:gateguard-fact-force`). Do not disable safety hooks that protect production data.

### Stop conditions

Only stop for genuine blockers requiring user input:
- an ambiguous requirement that cannot be resolved from the codebase or docs
- a destructive operation (production data deletion, force-push, payment)
- a failing test that is not clearly caused by the change being made

Do not stop to ask a planning question the user has already answered. Do not stop after reasoning instead of executing.

## Existing GURIQ modules (do not touch during unrelated work)

- `backend/app/modules/ai/` — Nova AI mentor
- `backend/app/modules/memory/` — memory, embeddings, semantic search
- `backend/app/modules/roadmap/` — roadmap lifecycle
- `backend/app/modules/missions/` — mission system
- `backend/app/modules/content/` — Phase 1 Content Foundation (in progress)