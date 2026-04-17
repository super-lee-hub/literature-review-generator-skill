---
name: literature-review-stage4-validate
description: Validate and optionally repair literature review outputs with deterministic evidence checks plus Codex subagents for ambiguous adjudication. Use when Codex needs to run Stage 4 Validate on review_draft_v2, citation_manifest_v2, docx, and supporting paper artifacts in the repo's skill-first pipeline.
---

# Literature Review Stage 4 Validate

- Keep the validation core deterministic.
- Use `runtime/stage_contracts.py`, `validation/review_validator.py`, and `services/repair_integration.py` as backing surfaces.
- Use `runtime/stage_payloads.py` to prepare deterministic validation context summaries before any adjudication subagents are spawned.
- Reserve subagents for ambiguous citation adjudication, repair planning, and optional repair application.

## Execution pattern

1. Load the Stage 3 truth set:
   - `review_draft_v2`
   - `citation_manifest_v2`
   - docx output
   - paper artifacts and preprocess evidence refs
2. Run deterministic validation first and write `validation_report.json`.
3. If findings are ambiguous or repair is enabled, spawn focused subagents to:
   - adjudicate unresolved citation issues
   - draft `repair_plan.json`
   - help apply repairs through deterministic repair surfaces
4. Re-run deterministic validation after repair and persist:
   - `repair_apply_result.json`
   - `applied_patch_*.json` when produced
   - repaired docx/artifact refs when applicable

## Guardrails

- Keep validation and repair independent from `Validator_API` and external provider config.
- Surface unresolved citations as explicit findings; do not silently drop them.
- Preserve artifact lineage back to the originating validation report and Stage 3 truth artifacts.

## Completion rule

- Finish only when validation artifacts are written and any applied repair result is traceable to the originating report.
