"""Canonical skill-first runtime package for AI-operated literature review workflows."""

from runtime.architecture_gates import (
    DEFAULT_CANONICAL_SCAN_ROOTS,
    DEFAULT_EXCLUDED_SCAN_ROOTS,
    ArchitectureGateScope,
    build_architecture_gate_scope,
    collect_scannable_paths,
    scan_paths_for_forbidden_patterns,
)
from runtime.capability_policy import (
    DEFAULT_STAGE1_CAPABILITY_POLICY,
    CapabilityPolicy,
    Stage1CapabilityDecision,
    decide_stage1_capability,
)
from runtime.job_spec import JobSpec, SourceSpec, load_job_spec, save_job_spec
from runtime.stage_contracts import (
    PaperWorkItem,
    SourceBundle,
    StageArtifactRef,
    StageResult,
)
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
from runtime.subagent_policy import (
    DEFAULT_STAGE1_SUBAGENT_POLICY,
    Stage1FailureKind,
    StageSubagentPolicy,
    classify_stage1_failure,
)

__all__ = [
    "ArchitectureGateScope",
    "CapabilityPolicy",
    "DEFAULT_CANONICAL_SCAN_ROOTS",
    "DEFAULT_EXCLUDED_SCAN_ROOTS",
    "DEFAULT_STAGE1_CAPABILITY_POLICY",
    "DEFAULT_STAGE1_SUBAGENT_POLICY",
    "JobSpec",
    "PaperWorkItem",
    "SourceBundle",
    "SourceSpec",
    "Stage1CapabilityDecision",
    "Stage1AnalysisWorkItem",
    "Stage1FailureKind",
    "Stage2OutlineInput",
    "Stage3SectionWorkItem",
    "Stage4ValidationInput",
    "StageArtifactRef",
    "StageResult",
    "StageSubagentPolicy",
    "classify_stage1_failure",
    "build_architecture_gate_scope",
    "build_stage1_analysis_work_items",
    "build_stage2_outline_input",
    "build_stage3_section_work_items",
    "build_stage4_validation_input",
    "collect_scannable_paths",
    "decide_stage1_capability",
    "load_job_spec",
    "save_job_spec",
    "scan_paths_for_forbidden_patterns",
]


def __getattr__(name: str):
    if name == "CanonicalRuntime":
        from runtime.orchestrator import CanonicalRuntime

        return CanonicalRuntime
    raise AttributeError(name)
