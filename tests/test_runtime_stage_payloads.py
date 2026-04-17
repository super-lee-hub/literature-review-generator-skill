from __future__ import annotations

from runtime.stage_contracts import build_source_bundle
from runtime.job_spec import JobSpec, SourceSpec
from runtime.orchestrator import CanonicalRuntime
from runtime.stage_payloads import (
    build_stage1_analysis_work_items,
    build_stage2_outline_input,
    build_stage3_section_work_items,
    build_stage4_validation_input,
)


def test_build_stage1_analysis_work_items_preserves_preprocess_and_capability_metadata() -> None:
    source_bundle = build_source_bundle(
        source_mode="direct",
        project_name="demo",
        papers=[
            {
                "title": "Paper One",
                "authors": ["Smith, John"],
                "pdf_path": "D:/papers/paper-one.pdf",
            }
        ],
    )
    paper_key = source_bundle.paper_work_items[0].canonical_paper_key
    work_items = build_stage1_analysis_work_items(
        source_bundle=source_bundle,
        preprocess_evidence_by_paper_key={
            paper_key: {"normalized_md_path": "normalized.md"}
        },
        visual_refs_by_paper_key={
            paper_key: [{"artifact_id": "fig-1"}, {"artifact_id": "fig-2"}]
        },
    )

    assert len(work_items) == 1
    payload = work_items[0].to_dict()
    assert payload["paper_key"] == paper_key
    assert payload["preprocess_evidence"]["normalized_md_path"] == "normalized.md"
    assert payload["capability_decision"]["selected_visual_count"] == 2


def test_build_stage2_outline_input_hashes_each_summary() -> None:
    payload = build_stage2_outline_input(
        project_name="demo",
        summaries=[
            {"paper_info": {"title": "A"}, "status": "success"},
            {"paper_info": {"title": "B"}, "status": "success"},
        ],
    ).to_dict()

    assert payload["project_name"] == "demo"
    assert payload["summary_count"] == 2
    assert len(payload["source_summary_hashes"]) == 2
    assert payload["source_summary_hashes"][0] != payload["source_summary_hashes"][1]


def test_build_stage3_section_work_items_flattens_adopted_outline() -> None:
    reviewed_outline = {
        "artifact_type": "reviewed_outline_document",
        "artifact_version": "v1",
        "created_from_job_id": "job-1",
        "created_at": "2026-01-01T00:00:00Z",
        "original_outline_id": "outline-1",
        "reviewed_outline_id": "outline-2",
        "adopted_at": "2026-01-01T00:10:00Z",
        "adopted_by": "codex",
        "outline": {
            "artifact_type": "outline_document",
            "artifact_version": "v1",
            "created_from_job_id": "job-1",
            "created_at": "2026-01-01T00:00:00Z",
            "outline_id": "outline-1",
            "outline_version": "v1",
            "source_summary_hashes": ["hash-a"],
            "generator_model": "codex",
            "review_status": "adopted",
            "critiques": [],
            "arbitration_result_id": None,
            "metadata": {},
            "sections": [
                {
                    "section_id": "sec-1",
                    "title": "Introduction",
                    "purpose": "Frame the topic",
                    "supporting_summary_refs": ["sum-1"],
                    "children": [{"section_id": "sec-1-1", "title": "Context", "purpose": "", "supporting_summary_refs": [], "children": []}],
                },
                {
                    "section_id": "sec-2",
                    "title": "Findings",
                    "purpose": "Summarize results",
                    "supporting_summary_refs": ["sum-2"],
                    "children": [],
                },
            ],
        },
    }

    work_items = [item.to_dict() for item in build_stage3_section_work_items(outline_payload=reviewed_outline)]

    assert [item["section_title"] for item in work_items] == ["Introduction", "Findings"]
    assert work_items[0]["child_titles"] == ["Context"]
    assert work_items[1]["supporting_summary_refs"] == ["sum-2"]


def test_build_stage4_validation_input_summarizes_validation_targets() -> None:
    review_draft = {
        "artifact_version": "v2",
        "content": {
            "sections": [
                {"section_number": 1, "blocks": [{"block_id": "b1"}, {"block_id": "b2"}]},
                {"section_number": 2, "blocks": [{"block_id": "b3"}]},
            ]
        },
    }
    citation_manifest = {
        "artifact_version": "v2",
        "occurrences": [
            {"occurrence_id": "occ-1", "paper_id": "paper-1"},
            {"occurrence_id": "occ-2", "paper_id": "unknown"},
        ],
        "citation_sets": [{"citation_set_key": "paper-1"}],
    }
    paper_artifacts = [
        {"paper_identity": {"canonical_paper_key": "paper-1"}},
        {"paper_identity": {"canonical_paper_key": "paper-2"}},
    ]

    payload = build_stage4_validation_input(
        review_draft=review_draft,
        citation_manifest=citation_manifest,
        paper_artifacts=paper_artifacts,
    ).to_dict()

    assert payload["review_section_count"] == 2
    assert payload["review_block_count"] == 3
    assert payload["citation_occurrence_count"] == 2
    assert payload["citation_set_count"] == 1
    assert payload["unresolved_occurrence_count"] == 1
    assert payload["cited_paper_ids"] == ["paper-1", "unknown"]
    assert payload["available_paper_keys"] == ["paper-1", "paper-2"]


def test_canonical_runtime_prepares_stage_payloads_from_workspace_artifacts(tmp_path) -> None:
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    (pdf_dir / "paper1.pdf").write_bytes(b"%PDF-1.4\n%mock\n")
    runtime = CanonicalRuntime(
        JobSpec(
            project_name="payload-demo",
            source=SourceSpec(mode="direct", pdf_folder=str(pdf_dir)),
            output_base_dir=str(tmp_path / "output"),
        ),
        repo_root=tmp_path,
    )

    source_bundle = runtime.build_source_bundle()
    runtime.persist_stage1_results(
        [
            {
                "paper_info": source_bundle.paper_work_items[0].paper_info,
                "status": "success",
                "ai_summary": {
                    "summary": "Mock summary",
                    "methodology": "Mock method",
                    "findings": "Mock findings",
                    "conclusions": "Mock conclusions",
                    "routing": {"paper_type": "empirical"},
                    "core_analysis": {
                        "summary": "Mock summary",
                        "methodology": "Mock method",
                        "findings": "Mock findings",
                        "conclusions": "Mock conclusions",
                    },
                    "quality_audit": {"completeness": "partial"},
                },
                "text_length": 123,
                "processing_time": "0.1s",
                "preprocess": {"normalized_md_path": "normalized.md"},
                "stage1_input": {"input_mode": "text_only", "fallback_reason": "smoke", "multimodal_capability": {}},
            }
        ]
    )
    runtime.persist_outline(markdown_text="## Introduction\n\n## Findings", adopt=True)
    outline_md = runtime.job_workspace.artifact_path("payload-demo_literature_review_outline.md")
    runtime.persist_review(
        outline_markdown_path=outline_md,
        review_sections=[
            {"section_number": 1, "section_title": "Introduction", "content": "Intro [[cite:paper1.pdf]]"},
            {"section_number": 2, "section_title": "Findings", "content": "Results (Example, 2024)."},
        ],
        references=["Example, A. (2024). Mock reference. Journal."],
    )

    stage1_items = runtime.prepare_stage1_work_items()
    stage2_input = runtime.prepare_stage2_outline_input().to_dict()
    stage3_items = runtime.prepare_stage3_section_work_items()
    stage4_input = runtime.prepare_stage4_validation_input().to_dict()

    assert len(stage1_items) == 1
    assert stage2_input["summary_count"] == 1
    assert [item.section_title for item in stage3_items] == ["Introduction", "Findings"]
    assert stage4_input["review_section_count"] == 2
