---
name: literature-review-stage3-review
description: Compose the literature review draft, citation manifest, and deterministic docx render for Codex. Use when Codex needs to run Stage 3 Review from adopted outline plus summaries while preserving review_draft_v2 and citation_manifest_v2 as canonical truth artifacts.
---

# Literature Review Stage 3 Review

- Treat Stage 3 as one user-facing stage with two parts:
  1. agentic review composition
  2. deterministic docx render
- Use `runtime/stage_contracts.py` for stage boundaries and `runtime/subagent_policy.py` for section-writer orchestration.
- Use `runtime/stage_payloads.py` to derive deterministic section-writing work items from the adopted outline.
- Reuse `services/review_draft.py`, `services/citation_manifest.py`, `report_generator.py` when relevant, and `docx_writer.py` as deterministic backing surfaces.

## Execution pattern

1. Read adopted outline JSON/markdown plus Stage 1 summaries.
2. Spawn bounded section-writing subagents for AI-generation work.
3. Assemble the canonical review artifacts locally:
   - `review_drafts/${project}_review_draft_v2.json`
   - `citation_manifests/${project}_citation_manifest_v2.json`
   - compatibility `citation_manifest_v1.json` when required
4. Run deterministic docx render inside this stage and write `${project}_literature_review.docx`.

## Review truth rules

- Preserve `review_draft_v2` block structure, including `block_source`, `span_map`, and `local_ref_id`.
- Preserve `citation_manifest_v2` as the primary citation truth source.
- Treat docx render failures as Stage 3 failures. Do not defer them to Stage 4.
- Do not call `_call_ai_api` or route review composition through legacy writer config.

## Completion rule

- Finish only when review draft, citation manifest, and docx outputs are all registry-linked and mutually consistent enough for Stage 4 validation.
