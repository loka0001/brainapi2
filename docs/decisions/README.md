# Architecture decision records

Each file records one decision: what was decided, why, and what follows from it.

| ADR | Title | Status | Date | Summary |
| --- | --- | --- | --- | --- |
| 001 | [Ingestion Structure](001-ingestion-structure.md) | Accepted | 2026-07-27 | **Stub: no decision text yet.** |
| 002 | [Structured Ingestion Dual-Mode Contract](002-structured-ingestion-specific-processing.md) | Accepted | 2026-08-05 | `/ingest/structured` takes an explicit `mode`: `deterministic`, `hybrid` or `enrich`. |
| 003 | [Simple one-shot context API retrieval](003-simple-one-shot-context-api-retrieval.md) (from the file name) | None | None | **Stub: no decision text yet.** |
| 004 | [Agentic navigation retrieval](004-agentic-navigation-retrieval.md) (from the file name) | None | None | **Stub: no decision text yet.** |
| 005 | [Hybrid One-Shot Context Retrieval over Agentic Navigation](005-hybrid-one-shot-context-retrieval.md) | Accepted, partially superseded by ADR-006 | 2026-07-28 | Keep the one-shot context API and enrich a single call with hybrid retrieval. |
| 006 | [Two-Tier Retrieval with a Sub-Second Context API](006-two-tier-retrieval-latency-budget.md) | Accepted | 2026-07-28 | Split retrieval into two tiers so that the context API answers in under a second. |
| 007 | [Three Product Surfaces on One Knowledge Base](007-three-product-surfaces-one-kb.md) | Accepted | 2026-08-18 | Add search as a product beside memory and recommendations, on the same brain. |
| 008 | [Query-Gated Personalized Search on Retrieved Hits](008-query-gated-search-personalization.md) | Accepted | 2026-08-21 | An optional `target` reorders hits that search has already retrieved. |

## Relationships

- ADR-006 supersedes ADR-005 on retrieval latency and request defaults. The hybrid one-shot design of ADR-005 stands.
- ADR-007 does not supersede ADR-005 or ADR-006. It adds search beside the memory path they define.
- ADR-008 extends ADR-007 and does not supersede it.

## How to propose a new ADR

1. Copy the structure of an existing record, such as [ADR-002](002-structured-ingestion-specific-processing.md): Status, Date, Context, Decision, Alternatives Considered, Consequences.
2. Name the file with the next free number and a short title: `009-short-title.md`.
3. If it changes an earlier decision, say so under Status in both files.
4. Add a row to the table above, and a line under Relationships if there is one.
