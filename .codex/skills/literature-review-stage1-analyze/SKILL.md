---
name: literature-review-stage1-analyze
description: Analyze normalized paper source bundles into canonical literature-review summaries with Codex subagents. Use when Codex needs to run Stage 1 Analyze in the repo's skill-first pipeline and emit schema-compatible summaries plus per-paper artifacts.
---

# Literature Review Stage 1 Analyze

- Treat Stage 1 as agentic generation plus deterministic normalization.
- Read source bundles from `runtime/stage_contracts.py`.
- Use `runtime/capability_policy.py` for text-vs-visual decisions and `runtime/subagent_policy.py` for bounded paper-worker orchestration.
- Use `runtime/stage_payloads.py` to prepare deterministic Stage 1 work items before handing generation work to subagents.
- Normalize all successful outputs through `summary_schema.py`.

## Execution pattern

1. Load work items and preprocess evidence for each paper.
2. Spawn bounded paper-analysis subagents for AI generation work.
3. Keep local deterministic code responsible for:
   - assembling stage inputs
   - applying capability policy
   - normalizing to `summary_v2_lite`
   - writing workspace artifacts
4. Persist:
   - `${project}_summaries.json`
   - `paper_artifacts/{hash}.json`
   - `stage1_progress_snapshot.json`

## Required policy

- Default to text-first with explicit visual-bundle support when `runtime/capability_policy.py` allows it.
- Honor the approved limits: max 4 concurrent paper workers, retry budget 2 total attempts per paper, explicit failure classification.
- Do not use provider metadata, `ai_interface.py`, or `get_summary_from_ai*`.

## Summary contract

- Every success entry must preserve canonical `routing`, `core_analysis`, and `quality_audit`.
- Keep paper-level evidence refs and failure reasons available for Stage 4 validation.

## Completion rule

- Finish only when summaries and paper artifacts are workspace-registered and resumable.
