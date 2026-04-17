---
name: literature-review-orchestrator
description: Orchestrate the repo-local skill-first literature review pipeline for Codex. Use when Codex needs to run the canonical Analyze -> Outline -> Review -> Validate workflow, or any single stage, from PDF-folder or Zotero-report+library inputs without using human GUI/CLI entrypoints.
---

# Literature Review Orchestrator

- Treat this skill as the canonical entrypoint for agent-operated runs in this repo.
- Route deterministic state, resume, and artifact bookkeeping through `runtime/job_spec.py`, `runtime/stage_contracts.py`, and `runtime/orchestrator.py`.
- Treat `main.py`, `services/workflow_facade.py`, `services/job_runner.py`, and API-config execution paths as legacy-only, not canonical.

## Runbook

1. Normalize the request into a job spec and workspace contract.
2. Call `literature-review-source-intake` to build source bundles for either input mode.
3. Call `literature-review-stage1-analyze` to produce canonical summaries.
4. Call `literature-review-stage2-outline` to produce JSON outline truth plus markdown projection.
5. Call `literature-review-stage3-review` to produce `review_draft_v2`, `citation_manifest_v2`, and the deterministic `.docx` render subphase.
6. Call `literature-review-stage4-validate` to produce validation and optional repair artifacts.

## Subagent policy

- Use subagents for AI-generation work in Stages 1-4; keep orchestration, persistence, render, and verification local/deterministic.
- Prefer bounded stage-specific subagents over one giant worker.
- Let `runtime/subagent_policy.py` own concurrency, retry, and escalation rules.

## Stage taxonomy

- User-facing stages: Analyze -> Outline -> Review -> Validate.
- Internal checkpoints: intake/preprocess, summaries, outline, review draft + citation manifest, docx render, validation/repair.
- Keep docx render inside Stage 3. Do not split it into a fifth AI stage.

## Artifact spine

- Preserve and pass forward:
  - `${project}_summaries.json`
  - `*_outline_document.json`
  - `*_reviewed_outline.json` when adopted
  - `*_literature_review_outline.md`
  - `review_drafts/${project}_review_draft_v2.json`
  - `citation_manifests/${project}_citation_manifest_v2.json`
  - compatibility `citation_manifest_v1.json` when required
  - `${project}_literature_review.docx`
  - validation and repair artifacts

## Completion rule

- If the user asks for a single stage, verify prerequisites, run only that stage, and preserve downstream-compatible artifacts.
- If the user asks for end-to-end execution, stop only after validation results are written or a hard blocker is recorded in workspace artifacts.
