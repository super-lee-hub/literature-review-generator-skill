from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Mapping


@dataclass(frozen=True)
class CapabilityPolicy:
    supports_visual_bundle: bool = True
    max_visual_refs_per_paper: int = 8
    text_first_fallback_reason: str = "policy_text_first_fallback"
    max_concurrency: int = 4
    total_attempt_budget: int = 2

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Stage1CapabilityDecision:
    input_mode: str
    supports_visual_bundle: bool
    selected_visual_count: int
    max_visual_refs_per_paper: int
    fallback_reason: str
    max_concurrency: int
    total_attempt_budget: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


DEFAULT_STAGE1_CAPABILITY_POLICY = CapabilityPolicy()


def decide_stage1_capability(
    *,
    visual_bundle: Mapping[str, Any] | None = None,
    policy: CapabilityPolicy = DEFAULT_STAGE1_CAPABILITY_POLICY,
) -> Stage1CapabilityDecision:
    selected_visual_refs = [
        item
        for item in (dict(visual_bundle or {}).get("selected_visual_refs") or [])
        if isinstance(item, Mapping)
    ]
    allowed_visuals = selected_visual_refs[: policy.max_visual_refs_per_paper]
    if not policy.supports_visual_bundle:
        return Stage1CapabilityDecision(
            input_mode="text_only",
            supports_visual_bundle=False,
            selected_visual_count=len(allowed_visuals),
            max_visual_refs_per_paper=policy.max_visual_refs_per_paper,
            fallback_reason=policy.text_first_fallback_reason,
            max_concurrency=policy.max_concurrency,
            total_attempt_budget=policy.total_attempt_budget,
        )
    if not allowed_visuals:
        return Stage1CapabilityDecision(
            input_mode="text_only",
            supports_visual_bundle=policy.supports_visual_bundle,
            selected_visual_count=0,
            max_visual_refs_per_paper=policy.max_visual_refs_per_paper,
            fallback_reason="no_selected_visuals",
            max_concurrency=policy.max_concurrency,
            total_attempt_budget=policy.total_attempt_budget,
        )
    return Stage1CapabilityDecision(
        input_mode="text_plus_visual_bundle",
        supports_visual_bundle=True,
        selected_visual_count=len(allowed_visuals),
        max_visual_refs_per_paper=policy.max_visual_refs_per_paper,
        fallback_reason="",
        max_concurrency=policy.max_concurrency,
        total_attempt_budget=policy.total_attempt_budget,
    )


def decide_stage1_input_mode(
    *,
    policy: CapabilityPolicy = DEFAULT_STAGE1_CAPABILITY_POLICY,
    requested_visual_refs: int = 0,
    visual_ref_count: int = 0,
) -> Stage1CapabilityDecision:
    count = max(int(requested_visual_refs or 0), int(visual_ref_count or 0))
    bundle = {"selected_visual_refs": [{} for _ in range(count)]}
    return decide_stage1_capability(policy=policy, visual_bundle=bundle)
