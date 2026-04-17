from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from hashlib import sha256
from typing import Any, Dict, Iterable, List, Mapping, Sequence

from outline.models import OutlineDocument, ReviewedOutlineDocument
from runtime.capability_policy import CapabilityPolicy, DEFAULT_STAGE1_CAPABILITY_POLICY, decide_stage1_capability
from runtime.stage_contracts import SourceBundle
from services.citation_manifest import unresolved_occurrences


def _stable_hash(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Stage1AnalysisWorkItem:
    paper_key: str
    source_mode: str
    paper_info: Dict[str, Any]
    source_descriptor: Dict[str, Any]
    preprocess_evidence: Dict[str, Any]
    capability_decision: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Stage2OutlineInput:
    project_name: str
    summary_count: int
    source_summary_hashes: List[str]
    summaries: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Stage3SectionWorkItem:
    section_number: int
    section_id: str
    section_title: str
    purpose: str
    supporting_summary_refs: List[str]
    child_titles: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Stage4ValidationInput:
    review_section_count: int
    review_block_count: int
    citation_occurrence_count: int
    citation_set_count: int
    unresolved_occurrence_count: int
    cited_paper_ids: List[str]
    available_paper_keys: List[str]
    validation_targets: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_stage1_analysis_work_items(
    *,
    source_bundle: SourceBundle,
    preprocess_evidence_by_paper_key: Mapping[str, Mapping[str, Any]] | None = None,
    visual_refs_by_paper_key: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    capability_policy: CapabilityPolicy = DEFAULT_STAGE1_CAPABILITY_POLICY,
) -> List[Stage1AnalysisWorkItem]:
    preprocess_map = dict(preprocess_evidence_by_paper_key or {})
    visual_map = dict(visual_refs_by_paper_key or {})
    work_items: List[Stage1AnalysisWorkItem] = []
    for item in source_bundle.paper_work_items:
        paper_key = item.canonical_paper_key
        selected_visual_refs = [dict(ref) for ref in visual_map.get(paper_key, []) if isinstance(ref, Mapping)]
        capability = decide_stage1_capability(
            visual_bundle={"selected_visual_refs": selected_visual_refs},
            policy=capability_policy,
        )
        work_items.append(
            Stage1AnalysisWorkItem(
                paper_key=paper_key,
                source_mode=item.source_mode,
                paper_info=dict(item.paper_info),
                source_descriptor=dict(item.source_descriptor),
                preprocess_evidence=dict(preprocess_map.get(paper_key, {})),
                capability_decision=capability.to_dict(),
            )
        )
    return work_items


def build_stage2_outline_input(
    *,
    project_name: str,
    summaries: Iterable[Mapping[str, Any]],
) -> Stage2OutlineInput:
    normalized_summaries = [dict(summary) for summary in summaries]
    hashes = [_stable_hash(summary) for summary in normalized_summaries]
    return Stage2OutlineInput(
        project_name=project_name,
        summary_count=len(normalized_summaries),
        source_summary_hashes=hashes,
        summaries=normalized_summaries,
    )


def build_stage3_section_work_items(
    *,
    outline_payload: Mapping[str, Any],
) -> List[Stage3SectionWorkItem]:
    if "outline" in outline_payload:
        outline = ReviewedOutlineDocument.from_dict(dict(outline_payload)).outline
    else:
        outline = OutlineDocument.from_dict(dict(outline_payload))

    work_items: List[Stage3SectionWorkItem] = []
    for index, section in enumerate(outline.sections, start=1):
        work_items.append(
            Stage3SectionWorkItem(
                section_number=index,
                section_id=section.section_id,
                section_title=section.title,
                purpose=section.purpose,
                supporting_summary_refs=list(section.supporting_summary_refs),
                child_titles=[child.title for child in section.children],
            )
        )
    return work_items


def build_stage4_validation_input(
    *,
    review_draft: Mapping[str, Any],
    citation_manifest: Mapping[str, Any],
    paper_artifacts: Sequence[Mapping[str, Any]],
) -> Stage4ValidationInput:
    sections = list((review_draft.get("content") or {}).get("sections", []))
    occurrences = list(citation_manifest.get("occurrences", []))
    citation_sets = list(citation_manifest.get("citation_sets", []))
    cited_paper_ids = sorted(
        {
            str(occurrence.get("paper_id") or "").strip()
            for occurrence in occurrences
            if str(occurrence.get("paper_id") or "").strip()
        }
    )
    available_paper_keys = sorted(
        {
            str((artifact.get("paper_identity") or {}).get("canonical_paper_key") or "").strip()
            for artifact in paper_artifacts
            if str((artifact.get("paper_identity") or {}).get("canonical_paper_key") or "").strip()
        }
    )
    return Stage4ValidationInput(
        review_section_count=len(sections),
        review_block_count=sum(len(section.get("blocks", [])) for section in sections),
        citation_occurrence_count=len(occurrences),
        citation_set_count=len(citation_sets),
        unresolved_occurrence_count=len(unresolved_occurrences(dict(citation_manifest))),
        cited_paper_ids=cited_paper_ids,
        available_paper_keys=available_paper_keys,
        validation_targets={
            "review_draft_version": str(review_draft.get("artifact_version") or ""),
            "citation_manifest_version": str(citation_manifest.get("artifact_version") or ""),
        },
    )
