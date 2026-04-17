---
name: literature-review-source-intake
description: Normalize literature-review inputs into canonical source bundles for Codex. Use when Codex needs to ingest a PDF folder or a Zotero report plus library into the repo's skill-first pipeline before Stage 1 analysis.
---

# Literature Review Source Intake

- Keep this skill mostly deterministic.
- Use `runtime/job_spec.py` and `runtime/stage_contracts.py` as the source-of-truth contract for `SourceBundle` and per-paper work items.
- Reuse existing repo logic under `preprocess/service.py`, `services/source_normalizer.py`, `zotero_parser.py`, and `file_finder.py`.
- Do not instantiate the legacy `LiteratureReviewGenerator`.

## Intake flow

1. Read the job spec and detect one of two supported modes:
   - PDF folder
   - Zotero report + library
2. Resolve papers into reproducible work items with stable ids and source metadata.
3. Run preprocessing and capture deterministic evidence refs such as normalized markdown, plain text, page index, chunks, diagnostics, and prepare manifest.
4. Persist source-bundle artifacts into the workspace paths defined by `runtime/stage_contracts.py`.
5. Return source bundles ready for Stage 1 paper analyzers.

## Subagent rule

- Do not spend subagents on basic parsing, attachment lookup, or preprocessing.
- Use a subagent only when ambiguous source resolution needs agentic adjudication that deterministic parsing cannot settle.

## Output contract

- Emit source bundles that preserve upstream evidence needed by later stages:
  - resolved source metadata
  - preprocess artifact refs
  - per-paper work item ids
  - failure classification for missing or unusable sources

## Guardrails

- Support PDF-folder and Zotero modes in the same contract.
- Keep intake outputs compatible with the retained artifact spine that later stages consume.
- Keep this stage independent from GUI, CLI, and provider-config surfaces.
