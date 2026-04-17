from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from docx_writer import create_word_document, generate_apa_references_from_manifest
from outline.arbitration import adopt_outline, run_arbitration
from outline.generator import create_outline_from_markdown, create_outline_from_sections
from outline.legacy_adapter import reviewed_outline_to_markdown
from outline.models import OutlineDocument
from runtime.architecture_gates import ArchitectureGateScope, collect_scannable_paths, scan_paths_for_forbidden_patterns
from runtime.job_spec import JobSpec
from runtime.source_intake import build_direct_source_bundle, build_zotero_source_bundle
from runtime.stage_payloads import (
    Stage1AnalysisWorkItem,
    Stage2OutlineInput,
    Stage3SectionWorkItem,
    Stage4ValidationInput,
    build_stage1_analysis_work_items,
    build_stage2_outline_input,
    build_stage3_section_work_items,
    build_stage4_validation_input,
)
from runtime.stage_contracts import SourceBundle, StageArtifactRef, StageResult
from services.artifact_registry import ArtifactDependencyRef, ArtifactRegistry
from services.citation_manifest import build_citation_manifest_v2_from_review_draft
from services.job_workspace import JobWorkspace, atomic_write_json, utc_now_iso
from services.paper_artifact import build_paper_artifact_v1
from services.progress_state import (
    Stage1ProgressSnapshot,
    determine_resume_state,
    write_stage1_progress_snapshot,
)
from services.review_draft import build_review_draft_v2
from summary_schema import normalize_ai_summary
from validation.review_validator import ReviewValidationReport, ReviewValidator


LOGGER_NAME = "runtime.orchestrator"


class _DocxGeneratorAdapter:
    def __init__(self, logger: logging.Logger, summaries: List[Dict[str, Any]]) -> None:
        self.logger = logger
        self.config: Dict[str, Any] = {}
        self.summaries = summaries


class CanonicalRuntime:
    """Canonical skill-first runtime using the retained durability substrate."""

    OUTLINE_ARTIFACT_ID = "literature_review_outline"
    OUTLINE_ARTIFACT_ROLE = "outline"
    OUTLINE_ARTIFACT_TYPE = "literature_review_outline"
    OUTLINE_ARTIFACT_VERSION = "v1"

    REVIEW_DRAFT_V2_ARTIFACT_ID = "review_draft_v2:full_review"
    REVIEW_DRAFT_V2_ARTIFACT_TYPE = "review_draft"
    REVIEW_DRAFT_V2_ARTIFACT_ROLE = "review_draft_v2"
    REVIEW_DRAFT_V2_ARTIFACT_VERSION = "v2"

    CITATION_MANIFEST_ARTIFACT_ID = "citation_manifest:v1"
    CITATION_MANIFEST_ARTIFACT_TYPE = "citation_manifest"
    CITATION_MANIFEST_ARTIFACT_ROLE = "citation_manifest"

    def __init__(self, job_spec: JobSpec, *, repo_root: str | Path = ".") -> None:
        job_spec.validate()
        self.job_spec = job_spec
        self.repo_root = Path(repo_root).resolve()
        self.logger = logging.getLogger(LOGGER_NAME)
        self.logger.setLevel(logging.INFO)
        self.job_workspace = JobWorkspace.create(job_spec.output_base_dir, job_spec.project_name)
        self.artifact_registry = ArtifactRegistry(self.job_workspace.paths.registry_path, self.job_workspace.job_id)
        self.summary_file = self.job_workspace.artifact_path(f"{job_spec.project_name}_summaries.json")
        self.summaries: List[Dict[str, Any]] = []
        self._write_latest_pointer(status="initialized", resume_state="non_resumable")

    @property
    def workspace_path(self) -> str:
        return self.job_workspace.root_dir

    def _write_latest_pointer(self, *, status: str, resume_state: str) -> None:
        self.job_workspace.write_latest_pointer(
            resume_state=resume_state,
            fingerprint_bundle=self.job_spec.fingerprint_bundle(),
            status=status,
        )

    def _docx_adapter(self) -> _DocxGeneratorAdapter:
        return _DocxGeneratorAdapter(self.logger, self.summaries)

    def _ensure_summaries_loaded(self) -> None:
        if not self.summaries:
            self.summaries = self._load_json_list(self.summary_file)

    def _register(
        self,
        *,
        artifact_role: str,
        artifact_type: str,
        artifact_version: str,
        path: str,
        producer: str,
        depends_on: Optional[List[ArtifactDependencyRef]] = None,
        artifact_id: str | None = None,
    ) -> StageArtifactRef:
        record = self.artifact_registry.register_file(
            artifact_role=artifact_role,
            artifact_type=artifact_type,
            artifact_version=artifact_version,
            path=path,
            producer=producer,
            depends_on=depends_on or [],
            artifact_id=artifact_id,
        )
        return StageArtifactRef(
            artifact_role=record.artifact_role,
            artifact_type=record.artifact_type,
            artifact_version=record.artifact_version,
            path=record.path,
            artifact_id=record.artifact_id,
        )

    def build_source_bundle(self) -> SourceBundle:
        if self.job_spec.source.mode == "direct":
            bundle = build_direct_source_bundle(
                project_name=self.job_spec.project_name,
                pdf_folder=self.job_spec.source.pdf_folder,
            )
        else:
            bundle = build_zotero_source_bundle(
                project_name=self.job_spec.project_name,
                zotero_report=self.job_spec.source.zotero_report,
                library_path=self.job_spec.source.library_path,
            )
        bundle_path = self.job_workspace.artifact_path("source_bundle.json")
        atomic_write_json(bundle_path, bundle.to_dict())
        self._register(
            artifact_role="source_bundle",
            artifact_type="source_bundle",
            artifact_version="v1",
            path=bundle_path,
            producer="runtime.orchestrator.CanonicalRuntime.build_source_bundle",
        )
        self._write_latest_pointer(status="source_bundle_ready", resume_state="non_resumable")
        return bundle

    def prepare_stage1_work_items(
        self,
        *,
        preprocess_evidence_by_paper_key: Mapping[str, Mapping[str, Any]] | None = None,
        visual_refs_by_paper_key: Mapping[str, List[Mapping[str, Any]]] | None = None,
    ) -> List[Stage1AnalysisWorkItem]:
        source_bundle = self._load_source_bundle()
        return build_stage1_analysis_work_items(
            source_bundle=source_bundle,
            preprocess_evidence_by_paper_key=preprocess_evidence_by_paper_key,
            visual_refs_by_paper_key=visual_refs_by_paper_key,
        )

    def prepare_stage2_outline_input(self) -> Stage2OutlineInput:
        self._ensure_summaries_loaded()
        if not self.summaries:
            raise ValueError("stage2 requires summaries")
        return build_stage2_outline_input(project_name=self.job_spec.project_name, summaries=self.summaries)

    def prepare_stage3_section_work_items(self) -> List[Stage3SectionWorkItem]:
        reviewed_outline_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_reviewed_outline.json")
        outline_doc_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_outline_document.json")
        if Path(reviewed_outline_path).exists():
            return build_stage3_section_work_items(outline_payload=self._load_json_dict(reviewed_outline_path))
        if Path(outline_doc_path).exists():
            return build_stage3_section_work_items(outline_payload=self._load_json_dict(outline_doc_path))
        raise ValueError("stage3 requires reviewed or draft outline artifacts")

    def prepare_stage4_validation_input(self) -> Stage4ValidationInput:
        review_draft_path = self.job_workspace.artifact_path(f"review_drafts/{self.job_spec.project_name}_review_draft_v2.json")
        citation_manifest_path = self.job_workspace.artifact_path(
            f"citation_manifests/{self.job_spec.project_name}_citation_manifest_v2.json"
        )
        return build_stage4_validation_input(
            review_draft=self._load_json_dict(review_draft_path),
            citation_manifest=self._load_json_dict(citation_manifest_path),
            paper_artifacts=self._load_paper_artifacts(),
        )

    def architecture_gate_report(self) -> Dict[str, Any]:
        scope = ArchitectureGateScope(extra_canonical_roots=self.job_spec.canonical_runtime_packages)
        scannable_paths = collect_scannable_paths(self.repo_root, scope=scope)
        findings = scan_paths_for_forbidden_patterns(scannable_paths)
        return {
            "scanned_paths": [path.relative_to(self.repo_root).as_posix() for path in scannable_paths],
            "finding_count": len(findings),
            "findings": [
                {"path": path, "pattern": pattern}
                for path, pattern in findings
            ],
            "scope": {
                "include": list(scope.canonical_prefixes()),
                "exclude": list(scope.excluded_prefixes()),
            },
        }

    @staticmethod
    def _paper_artifact_key(paper: Mapping[str, Any]) -> str:
        return str(paper.get("canonical_paper_key") or paper.get("source_paper_id") or paper.get("title") or "unknown").strip()

    @staticmethod
    def _paper_artifact_hash(paper_key: str) -> str:
        import hashlib

        return hashlib.sha256(paper_key.encode("utf-8")).hexdigest()[:16]

    def _paper_artifact_path(self, paper: Mapping[str, Any]) -> str:
        paper_key = self._paper_artifact_key(paper)
        artifact_hash = self._paper_artifact_hash(paper_key)
        return self.job_workspace.artifact_path(f"paper_artifacts/{artifact_hash}.json")

    def persist_stage1_results(self, results: Iterable[Mapping[str, Any]]) -> StageResult:
        normalized_results: List[Dict[str, Any]] = []
        artifact_refs: List[StageArtifactRef] = []

        for raw_result in results:
            result = dict(raw_result)
            paper_info = dict(result.get("paper_info") or {})
            result["paper_info"] = paper_info
            status = str(result.get("status") or "success")
            result["status"] = status
            if status == "success":
                result["ai_summary"] = normalize_ai_summary(result.get("ai_summary"))
            normalized_results.append(result)

        atomic_write_json(self.summary_file, normalized_results)
        self.summaries = normalized_results
        artifact_refs.append(
            self._register(
                artifact_role="summary_file",
                artifact_type="summary_file",
                artifact_version="v1",
                path=self.summary_file,
                producer="runtime.orchestrator.CanonicalRuntime.persist_stage1_results",
                artifact_id="summary_file",
            )
        )

        processed_keys: List[str] = []
        failed_keys: List[str] = []
        for result in normalized_results:
            paper = dict(result.get("paper_info") or {})
            paper_key = self._paper_artifact_key(paper)
            if result.get("status") == "success":
                processed_keys.append(paper_key)
                paper_artifact = build_paper_artifact_v1(
                    job_id=self.job_workspace.job_id,
                    paper=paper,
                    result=result,
                    paper_key=paper_key,
                )
                artifact_path = self._paper_artifact_path(paper)
                atomic_write_json(artifact_path, paper_artifact.to_dict())
                depends_on = []
                source_pdf = str(paper_artifact.source.get("source_pdf") or "")
                if source_pdf:
                    depends_on.append(
                        ArtifactDependencyRef(
                            artifact_type="source_pdf",
                            path=source_pdf,
                            content_hash=str(paper_artifact.source.get("source_pdf_fingerprint") or ""),
                        )
                    )
                depends_on.append(ArtifactDependencyRef(artifact_type="summary_file", path=self.summary_file))
                artifact_refs.append(
                    self._register(
                        artifact_role="paper_artifact",
                        artifact_type="paper_artifact",
                        artifact_version="v1",
                        path=artifact_path,
                        producer="runtime.orchestrator.CanonicalRuntime.persist_stage1_results",
                        depends_on=depends_on,
                        artifact_id=f"paper_artifact:{self._paper_artifact_hash(paper_key)}",
                    )
                )
            else:
                failed_keys.append(paper_key)

        snapshot_path = self.job_workspace.artifact_path("stage1_progress_snapshot.json")
        snapshot = Stage1ProgressSnapshot(
            artifact_type="stage1_progress_snapshot",
            artifact_version="v1",
            created_from_job_id=self.job_workspace.job_id,
            created_at=utc_now_iso(),
            project_name=self.job_spec.project_name,
            job_id=self.job_workspace.job_id,
            summary_file=self.summary_file,
            summary_count=len(normalized_results),
            processed_papers=processed_keys,
            failed_papers=failed_keys,
            fingerprint_bundle=self.job_spec.fingerprint_bundle(),
            checkpoint_file=None,
        )
        write_stage1_progress_snapshot(snapshot_path, snapshot)
        artifact_refs.append(
            self._register(
                artifact_role="stage1_progress_snapshot",
                artifact_type="stage1_progress_snapshot",
                artifact_version="v1",
                path=snapshot_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_stage1_results",
            )
        )

        resume_report = determine_resume_state(
            project_name=self.job_spec.project_name,
            job_id=self.job_workspace.job_id,
            summary_file=self.summary_file,
            progress_snapshot_file=snapshot_path,
            checkpoint_file=None,
            expected_fingerprint_bundle=self.job_spec.fingerprint_bundle(),
        )
        resume_path = self.job_workspace.artifact_path("resume_state_report.json")
        atomic_write_json(resume_path, asdict(resume_report))
        artifact_refs.append(
            self._register(
                artifact_role="resume_state_report",
                artifact_type="resume_state_report",
                artifact_version="v1",
                path=resume_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_stage1_results",
            )
        )

        self._write_latest_pointer(status="stage1_complete", resume_state=resume_report.state)
        return StageResult(
            stage_name="stage1_analyze",
            success=True,
            artifacts=artifact_refs,
            metadata={
                "summary_count": len(normalized_results),
                "processed_papers": processed_keys,
                "failed_papers": failed_keys,
            },
        )

    def persist_outline(
        self,
        *,
        markdown_text: str | None = None,
        sections_data: List[Dict[str, Any]] | None = None,
        generator_model: str = "codex-subagent",
        adopt: bool = True,
    ) -> StageResult:
        self._ensure_summaries_loaded()
        if not self.summaries:
            raise ValueError("stage2 requires summaries")

        if markdown_text:
            outline_doc: OutlineDocument = create_outline_from_markdown(
                markdown_text=markdown_text,
                job_id=self.job_workspace.job_id,
                generator_model=generator_model,
                summaries=self.summaries,
            )
        elif sections_data is not None:
            outline_doc = create_outline_from_sections(
                sections_data=sections_data,
                job_id=self.job_workspace.job_id,
                generator_model=generator_model,
                summaries=self.summaries,
            )
        else:
            raise ValueError("persist_outline requires markdown_text or sections_data")

        artifact_refs: List[StageArtifactRef] = []
        outline_doc_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_outline_document.json")
        atomic_write_json(outline_doc_path, outline_doc.to_dict())
        artifact_refs.append(
            self._register(
                artifact_role="outline_document",
                artifact_type="outline_document",
                artifact_version="v1",
                path=outline_doc_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_outline",
            )
        )

        effective_outline = outline_doc
        if adopt:
            arbitration_result = run_arbitration(
                outline=outline_doc,
                critiques=outline_doc.critiques,
                arbitrations=[],
                job_id=self.job_workspace.job_id,
                arbitrated_by="codex",
            )
            arbitration_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_outline_arbitration.json")
            atomic_write_json(arbitration_path, arbitration_result.to_dict())
            artifact_refs.append(
                self._register(
                    artifact_role="outline_arbitration_result",
                    artifact_type="outline_arbitration_result",
                    artifact_version="v1",
                    path=arbitration_path,
                    producer="runtime.orchestrator.CanonicalRuntime.persist_outline",
                )
            )
            reviewed_outline = adopt_outline(
                outline=outline_doc,
                arbitration_result=arbitration_result,
                job_id=self.job_workspace.job_id,
                adopted_by="codex",
            )
            reviewed_outline_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_reviewed_outline.json")
            atomic_write_json(reviewed_outline_path, reviewed_outline.to_dict())
            artifact_refs.append(
                self._register(
                    artifact_role="reviewed_outline_document",
                    artifact_type="reviewed_outline_document",
                    artifact_version="v1",
                    path=reviewed_outline_path,
                    producer="runtime.orchestrator.CanonicalRuntime.persist_outline",
                )
            )
            markdown_projection = reviewed_outline_to_markdown(reviewed_outline)
            effective_outline = reviewed_outline.outline
        else:
            markdown_projection = outline_doc.to_markdown()

        markdown_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_literature_review_outline.md")
        Path(markdown_path).write_text(markdown_projection, encoding="utf-8")
        artifact_refs.append(
            self._register(
                artifact_role=self.OUTLINE_ARTIFACT_ROLE,
                artifact_type=self.OUTLINE_ARTIFACT_TYPE,
                artifact_version=self.OUTLINE_ARTIFACT_VERSION,
                path=markdown_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_outline",
                depends_on=[ArtifactDependencyRef(artifact_type="summary_file", path=self.summary_file)],
                artifact_id=self.OUTLINE_ARTIFACT_ID,
            )
        )
        self._write_latest_pointer(status="stage2_complete", resume_state="strong_resumable")
        return StageResult(
            stage_name="stage2_outline",
            success=True,
            artifacts=artifact_refs,
            metadata={
                "outline_id": effective_outline.outline_id,
                "adopted": adopt,
                "section_count": len(effective_outline.sections),
            },
        )

    def persist_review(
        self,
        *,
        outline_markdown_path: str,
        review_sections: List[Dict[str, Any]],
        references: Optional[List[str]] = None,
        generation_mode: str = "full_review",
    ) -> StageResult:
        self._ensure_summaries_loaded()
        if not self.summaries:
            raise ValueError("stage3 requires summaries")

        review_draft = build_review_draft_v2(
            job_id=self.job_workspace.job_id,
            project_name=self.job_spec.project_name,
            draft_id=self.REVIEW_DRAFT_V2_ARTIFACT_ID,
            outline_artifact_id=self.OUTLINE_ARTIFACT_ID,
            outline_source_path=outline_markdown_path,
            summary_file=self.summary_file,
            review_word_path=self.job_workspace.artifact_path(f"{self.job_spec.project_name}_literature_review.docx"),
            sections=review_sections,
            references=references or [],
            generation_mode=generation_mode,
            paper_summaries=self.summaries,
        )
        review_draft_path = self.job_workspace.artifact_path(f"review_drafts/{self.job_spec.project_name}_review_draft_v2.json")
        atomic_write_json(review_draft_path, review_draft.to_dict())
        artifact_refs: List[StageArtifactRef] = []
        artifact_refs.append(
            self._register(
                artifact_role=self.REVIEW_DRAFT_V2_ARTIFACT_ROLE,
                artifact_type=self.REVIEW_DRAFT_V2_ARTIFACT_TYPE,
                artifact_version=self.REVIEW_DRAFT_V2_ARTIFACT_VERSION,
                path=review_draft_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_review",
                depends_on=[
                    ArtifactDependencyRef(artifact_type=self.OUTLINE_ARTIFACT_TYPE, path=outline_markdown_path),
                    ArtifactDependencyRef(artifact_type="summary_file", path=self.summary_file),
                ],
                artifact_id=self.REVIEW_DRAFT_V2_ARTIFACT_ID,
            )
        )

        citation_manifest_v2 = build_citation_manifest_v2_from_review_draft(
            job_id=self.job_workspace.job_id,
            project_name=self.job_spec.project_name,
            manifest_id=self.CITATION_MANIFEST_ARTIFACT_ID,
            review_draft_path=review_draft_path,
            review_word_path=self.job_workspace.artifact_path(f"{self.job_spec.project_name}_literature_review.docx"),
            review_draft_v2=review_draft.to_dict(),
            paper_summaries=self.summaries,
        )
        citation_manifest_path = self.job_workspace.artifact_path(
            f"citation_manifests/{self.job_spec.project_name}_citation_manifest_v2.json"
        )
        atomic_write_json(citation_manifest_path, citation_manifest_v2.to_dict())
        artifact_refs.append(
            self._register(
                artifact_role=self.CITATION_MANIFEST_ARTIFACT_ROLE,
                artifact_type=self.CITATION_MANIFEST_ARTIFACT_TYPE,
                artifact_version="v2",
                path=citation_manifest_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_review",
                depends_on=[ArtifactDependencyRef(artifact_type=self.REVIEW_DRAFT_V2_ARTIFACT_TYPE, path=review_draft_path)],
                artifact_id=self.CITATION_MANIFEST_ARTIFACT_ID,
            )
        )

        if self.job_spec.keep_legacy_projections:
            v1_projection_path = self.job_workspace.artifact_path(
                f"citation_manifests/{self.job_spec.project_name}_citation_manifest_v1.json"
            )
            v1_projection = {
                "artifact_type": "citation_manifest",
                "artifact_version": "v1",
                "created_from_job_id": citation_manifest_v2.created_from_job_id,
                "created_at": citation_manifest_v2.created_at,
                "manifest_identity": {**citation_manifest_v2.manifest_identity, "projection_from": "v2"},
                "review_reference": citation_manifest_v2.review_reference,
                "citations": [
                    {
                        "citation_id": occurrence.occurrence_id,
                        "paper_id": occurrence.paper_id,
                        "paper_key": occurrence.paper_key,
                        "citation_token": occurrence.citation_token,
                        "section_number": occurrence.section_number,
                        "section_title": occurrence.section_title,
                        "block_id": occurrence.block_id,
                        "block_order": occurrence.block_order,
                        "review_draft_version": citation_manifest_v2.review_draft_version,
                    }
                    for occurrence in citation_manifest_v2.occurrences
                ],
            }
            atomic_write_json(v1_projection_path, v1_projection)
            artifact_refs.append(
                self._register(
                    artifact_role="citation_manifest_v1_projection",
                    artifact_type="citation_manifest",
                    artifact_version="v1",
                    path=v1_projection_path,
                    producer="runtime.orchestrator.CanonicalRuntime.persist_review",
                    depends_on=[ArtifactDependencyRef(artifact_type=self.CITATION_MANIFEST_ARTIFACT_TYPE, path=citation_manifest_path)],
                    artifact_id="citation_manifest:v1_projection",
                )
            )

        docx_path = self.job_workspace.artifact_path(f"{self.job_spec.project_name}_literature_review.docx")
        references_from_manifest = generate_apa_references_from_manifest(
            citation_manifest_v2.to_dict(),
            self._docx_adapter(),
        )
        markdown_parts: List[str] = [f"# {self.job_spec.project_name} Literature Review"]
        for section in review_sections:
            title = str(section.get("section_title") or "").strip()
            content = str(section.get("content") or "").strip()
            if title:
                markdown_parts.extend(["", f"## {title}", ""])
            if content:
                markdown_parts.append(content)
        if references_from_manifest:
            markdown_parts.extend(["", "## References", ""])
            markdown_parts.extend(references_from_manifest)
        docx_ok = create_word_document(self._docx_adapter(), "\n".join(markdown_parts).strip(), docx_path)
        if not docx_ok:
            raise RuntimeError("failed to create docx output")
        artifact_refs.append(
            self._register(
                artifact_role="review_docx",
                artifact_type="docx_review",
                artifact_version="v1",
                path=docx_path,
                producer="runtime.orchestrator.CanonicalRuntime.persist_review",
                depends_on=[ArtifactDependencyRef(artifact_type=self.CITATION_MANIFEST_ARTIFACT_TYPE, path=citation_manifest_path)],
                artifact_id="review_docx",
            )
        )
        self._write_latest_pointer(status="stage3_complete", resume_state="strong_resumable")
        return StageResult(
            stage_name="stage3_review",
            success=True,
            artifacts=artifact_refs,
            metadata={
                "section_count": len(review_sections),
                "references_count": len(references_from_manifest),
            },
        )

    def run_validation(self, *, auto_apply_repairs: Optional[bool] = None) -> StageResult:
        review_draft_path = self.job_workspace.artifact_path(f"review_drafts/{self.job_spec.project_name}_review_draft_v2.json")
        citation_manifest_path = self.job_workspace.artifact_path(
            f"citation_manifests/{self.job_spec.project_name}_citation_manifest_v2.json"
        )
        review_draft = self._load_json_dict(review_draft_path)
        citation_manifest = self._load_json_dict(citation_manifest_path)
        paper_artifacts = self._load_paper_artifacts()
        validator = ReviewValidator(review_draft, citation_manifest, paper_artifacts)
        report = validator.validate()
        artifact_refs: List[StageArtifactRef] = []

        validation_path = self.job_workspace.report_path("validation_report.json")
        atomic_write_json(validation_path, _validation_report_to_dict(report))
        artifact_refs.append(
            self._register(
                artifact_role="validation_report",
                artifact_type="validation_report",
                artifact_version="v1",
                path=validation_path,
                producer="runtime.orchestrator.CanonicalRuntime.run_validation",
                depends_on=[
                    ArtifactDependencyRef(artifact_type=self.REVIEW_DRAFT_V2_ARTIFACT_TYPE, path=review_draft_path),
                    ArtifactDependencyRef(artifact_type=self.CITATION_MANIFEST_ARTIFACT_TYPE, path=citation_manifest_path),
                ],
                artifact_id=report.report_id,
            )
        )

        apply_repairs = self.job_spec.auto_apply_repairs if auto_apply_repairs is None else auto_apply_repairs
        if apply_repairs:
            from services.repair_integration import run_repair_pipeline

            pipeline_result = run_repair_pipeline(
                validation_report=report,
                review_draft=review_draft,
                citation_manifest=citation_manifest,
                paper_artifacts=paper_artifacts,
                job_id=self.job_workspace.job_id,
                workspace=self.job_workspace,
                registry=self.artifact_registry,
                auto_apply=True,
            )
            metadata = {"repair_pipeline": pipeline_result}
        else:
            metadata = {"repair_pipeline": {"applied": False}}

        self._write_latest_pointer(status="stage4_complete", resume_state="strong_resumable")
        return StageResult(
            stage_name="stage4_validate",
            success=True,
            artifacts=artifact_refs,
            metadata=metadata,
        )

    def _load_paper_artifacts(self) -> List[Dict[str, Any]]:
        paper_artifacts_dir = Path(self.job_workspace.artifact_path("paper_artifacts")).resolve()
        if not paper_artifacts_dir.exists():
            return []
        loaded: List[Dict[str, Any]] = []
        for path in sorted(paper_artifacts_dir.glob("*.json")):
            loaded.append(self._load_json_dict(path))
        return loaded

    def _load_source_bundle(self) -> SourceBundle:
        source_bundle_path = self.job_workspace.artifact_path("source_bundle.json")
        if Path(source_bundle_path).exists():
            return SourceBundle.from_dict(self._load_json_dict(source_bundle_path))
        return self.build_source_bundle()

    @staticmethod
    def _load_json_dict(path: str | Path) -> Dict[str, Any]:
        return json.loads(Path(path).read_text(encoding="utf-8"))

    @staticmethod
    def _load_json_list(path: str | Path) -> List[Dict[str, Any]]:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return [dict(item) for item in payload] if isinstance(payload, list) else []


def _validation_report_to_dict(report: ReviewValidationReport) -> Dict[str, Any]:
    return {
        "report_id": report.report_id,
        "created_at": report.created_at,
        "total_citations": report.total_citations,
        "supported_count": report.supported_count,
        "partial_support_count": report.partial_support_count,
        "unsupported_count": report.unsupported_count,
        "wrong_source_count": report.wrong_source_count,
        "needs_review_count": report.needs_review_count,
        "citation_results": [
            {
                "citation_id": item.citation_id,
                "paper_id": item.paper_id,
                "conclusion": item.conclusion.value,
                "root_causes": [cause.value for cause in item.root_causes],
                "details": item.details,
                "claim_text": item.claim_text,
                "claim_context": item.claim_context,
                "evidence_excerpt_list": item.evidence_excerpt_list,
                "reasoning_summary": item.reasoning_summary,
                "repair_hint": item.repair_hint,
                "citation_set_key": item.citation_set_key,
                "paper_ids": item.paper_ids,
                "block_ids": item.block_ids,
                "low_confidence": item.low_confidence,
            }
            for item in report.citation_results
        ],
    }


def _load_json_file(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _print_json(payload: Mapping[str, Any]) -> None:
    print(json.dumps(dict(payload), ensure_ascii=False, indent=2))


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Canonical skill-first runtime helper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_job_spec_argument(target: argparse.ArgumentParser) -> None:
        target.add_argument("--job-spec", required=True, help="Path to a canonical runtime job spec JSON file.")

    init_parser = subparsers.add_parser("init-workspace")
    add_job_spec_argument(init_parser)

    intake_parser = subparsers.add_parser("source-intake")
    add_job_spec_argument(intake_parser)

    stage1_parser = subparsers.add_parser("persist-stage1")
    add_job_spec_argument(stage1_parser)
    stage1_parser.add_argument("--results-json", required=True, help="JSON list of stage-1 paper results.")

    stage2_parser = subparsers.add_parser("persist-stage2")
    add_job_spec_argument(stage2_parser)
    stage2_group = stage2_parser.add_mutually_exclusive_group(required=True)
    stage2_group.add_argument("--outline-markdown", help="Path to markdown outline text.")
    stage2_group.add_argument("--sections-json", help="Path to structured outline sections JSON.")
    stage2_parser.add_argument("--no-adopt", action="store_true", help="Skip reviewed-outline adoption.")

    stage3_parser = subparsers.add_parser("persist-stage3")
    add_job_spec_argument(stage3_parser)
    stage3_parser.add_argument("--outline-markdown-path", required=True, help="Path to the outline markdown projection.")
    stage3_parser.add_argument("--review-sections-json", required=True, help="JSON file containing section_number/section_title/content items.")
    stage3_parser.add_argument("--references-json", help="Optional JSON list of references.")

    stage4_parser = subparsers.add_parser("run-stage4")
    add_job_spec_argument(stage4_parser)
    stage4_parser.add_argument("--auto-apply-repairs", action="store_true", help="Apply repair pipeline automatically.")

    prep1_parser = subparsers.add_parser("prepare-stage1")
    add_job_spec_argument(prep1_parser)

    prep2_parser = subparsers.add_parser("prepare-stage2")
    add_job_spec_argument(prep2_parser)

    prep3_parser = subparsers.add_parser("prepare-stage3")
    add_job_spec_argument(prep3_parser)

    prep4_parser = subparsers.add_parser("prepare-stage4")
    add_job_spec_argument(prep4_parser)

    gate_parser = subparsers.add_parser("architecture-gate")
    add_job_spec_argument(gate_parser)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    runtime = CanonicalRuntime(JobSpec.from_dict(_load_json_file(args.job_spec)), repo_root=Path.cwd())

    if args.command == "init-workspace":
        _print_json(
            {
                "workspace_path": runtime.workspace_path,
                "registry_path": runtime.job_workspace.paths.registry_path,
                "summary_file": runtime.summary_file,
            }
        )
        return 0

    if args.command == "source-intake":
        bundle = runtime.build_source_bundle()
        _print_json(bundle.to_dict())
        return 0

    if args.command == "persist-stage1":
        result = runtime.persist_stage1_results(_load_json_file(args.results_json))
        _print_json(result.to_dict())
        return 0

    if args.command == "persist-stage2":
        markdown_text = Path(args.outline_markdown).read_text(encoding="utf-8") if args.outline_markdown else None
        sections_data = _load_json_file(args.sections_json) if args.sections_json else None
        result = runtime.persist_outline(markdown_text=markdown_text, sections_data=sections_data, adopt=not args.no_adopt)
        _print_json(result.to_dict())
        return 0

    if args.command == "persist-stage3":
        review_sections = _load_json_file(args.review_sections_json)
        references = _load_json_file(args.references_json) if args.references_json else None
        result = runtime.persist_review(
            outline_markdown_path=args.outline_markdown_path,
            review_sections=review_sections,
            references=references,
        )
        _print_json(result.to_dict())
        return 0

    if args.command == "run-stage4":
        result = runtime.run_validation(auto_apply_repairs=args.auto_apply_repairs)
        _print_json(result.to_dict())
        return 0

    if args.command == "prepare-stage1":
        _print_json({"work_items": [item.to_dict() for item in runtime.prepare_stage1_work_items()]})
        return 0

    if args.command == "prepare-stage2":
        _print_json(runtime.prepare_stage2_outline_input().to_dict())
        return 0

    if args.command == "prepare-stage3":
        _print_json({"sections": [item.to_dict() for item in runtime.prepare_stage3_section_work_items()]})
        return 0

    if args.command == "prepare-stage4":
        _print_json(runtime.prepare_stage4_validation_input().to_dict())
        return 0

    if args.command == "architecture-gate":
        _print_json(runtime.architecture_gate_report())
        return 0

    parser.error(f"unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
