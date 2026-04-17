---
name: literature-review-stage2-outline
description: Synthesize a JSON-first literature review outline from canonical summaries with Codex subagents. Use when Codex needs to run Stage 2 Outline in the repo's skill-first pipeline and preserve both internal outline truth and markdown projection.
---

# Literature Review Stage 2 Outline

- Treat outline JSON as truth and markdown as projection.
- Use `runtime/stage_contracts.py` plus the outline artifact models under `outline/models.py`.
- Use `runtime/stage_payloads.py` to package deterministic outline-synthesis input from Stage 1 summaries.
- Replace provider-config outline generation with subagent-backed synthesis.

## Execution pattern

1. Read normalized summaries from Stage 1 artifacts.
2. Spawn one or more outline-synthesis subagents to propose structure, grouping, and argument flow.
3. Assemble deterministic outline artifacts locally:
   - `*_outline_document.json`
   - `*_reviewed_outline.json` when adoption/review occurs
   - `*_literature_review_outline.md` as projection
4. Preserve registry linkage and adoption metadata through the runtime contract.

## Guardrails

- Keep markdown heading order exactly aligned to the adopted JSON outline order.
- Keep this stage independent from `Outline_API`, `Writer_API`, and `_call_ai_api`.
- Preserve enough structured outline metadata for Stage 3 section writing and citation mapping.

## Completion rule

- Finish only when JSON outline truth exists and the markdown projection is regenerated from that truth, not handcrafted separately.
