from __future__ import annotations

import importlib
import inspect
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

import pytest


def _import_runtime_module(module_name: str):
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name not in {module_name, "runtime", "runtime.orchestrator"}:
            raise
        module_path = Path.cwd() / Path(*module_name.split(".")).with_suffix(".py")
        if not module_path.exists():
            pytest.skip(f"{module_name} not implemented yet")
        spec = importlib.util.spec_from_file_location(f"_isolated_{module_name.replace('.', '_')}", module_path)
        if spec is None or spec.loader is None:
            pytest.skip(f"{module_name} not implemented yet")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module


def _serialize(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return value.to_dict()
    if hasattr(value, "model_dump") and callable(value.model_dump):
        return value.model_dump()
    if is_dataclass(value):
        return asdict(value)
    raise AssertionError(f"cannot serialize {type(value)!r}")


def _find_public_callable(module: Any, *names: str):
    for name in names:
        candidate = getattr(module, name, None)
        if callable(candidate):
            return candidate
    return None


def _build_policy(module: Any, **overrides: Any) -> Any:
    policy_cls = getattr(module, "CapabilityPolicy", None) or getattr(module, "Stage1CapabilityPolicy", None)
    policy_factory = _find_public_callable(
        module,
        "build_default_policy",
        "default_policy",
        "build_capability_policy",
        "build_stage1_capability_policy",
        "get_default_policy",
    )
    base_values = {
        "supports_visual_bundle": True,
        "max_visual_refs_per_paper": 3,
        "text_first_fallback_reason": "text-first fallback preserved",
        "max_concurrent_paper_workers": 4,
        "paper_worker_concurrency": 4,
        "retry_budget": 2,
        "total_retry_budget": 2,
        "quality_retry_budget": 1,
        "transport_retry_budget": 1,
        "failure_classification": "retryable_transport_error",
        "provider_config": {"api_base": "https://provider-a.example/v1", "model": "vision-model"},
    }
    base_values.update(overrides)

    if policy_cls is not None:
        signature = inspect.signature(policy_cls)
        kwargs = {
            name: base_values[name]
            for name in signature.parameters
            if name != "self" and name in base_values
        }
        return policy_cls(**kwargs)

    if policy_factory is None:
        available = ", ".join(sorted(name for name in dir(module) if not name.startswith("_")))
        raise AssertionError(f"no policy constructor/factory found in {module.__name__}; available={available}")

    signature = inspect.signature(policy_factory)
    kwargs = {
        name: base_values[name]
        for name in signature.parameters
        if name in base_values
    }
    return policy_factory(**kwargs)


def _resolve_decision(module: Any, policy: Any, **kwargs: Any) -> dict[str, Any]:
    decision_callable = _find_public_callable(
        module,
        "decide_stage1_input_mode",
        "select_stage1_input_mode",
        "resolve_stage1_input_mode",
        "decide_capability",
        "resolve_capability",
    )
    if decision_callable is None and hasattr(policy, "decide") and callable(policy.decide):
        decision_callable = policy.decide
    if decision_callable is None:
        return _serialize(policy)

    signature = inspect.signature(decision_callable)
    supported_kwargs = {
        "policy": policy,
        "visual_ref_count": 5,
        "requested_visual_refs": 5,
        "provider_config": kwargs.get("provider_config"),
        "paper_metadata": {"paper_id": "paper-001"},
    }
    call_kwargs = {
        name: supported_kwargs[name]
        for name in signature.parameters
        if name in supported_kwargs
    }
    return _serialize(decision_callable(**call_kwargs))


def test_capability_policy_public_surface_is_not_provider_config_driven() -> None:
    module = _import_runtime_module("runtime.capability_policy")
    policy = _build_policy(module)
    payload = _serialize(policy)
    decision_callable = _find_public_callable(
        module,
        "decide_stage1_capability",
        "decide_stage1_input_mode",
        "select_stage1_input_mode",
        "resolve_stage1_input_mode",
        "decide_capability",
        "resolve_capability",
    )

    policy_surface = "\n".join(f"{key}={value}" for key, value in sorted(payload.items())).lower()
    assert "supports_visual_bundle" in payload
    assert "text_first_fallback_reason" in payload
    assert "api_key" not in policy_surface
    assert "api_base" not in policy_surface
    assert "model" not in policy_surface
    if decision_callable is not None:
        signature = inspect.signature(decision_callable)
        assert "provider_config" not in signature.parameters
        assert "api_key" not in signature.parameters
        assert "api_base" not in signature.parameters
        assert "model" not in signature.parameters


def test_capability_policy_preserves_text_first_fallback_metadata_in_decisions() -> None:
    module = _import_runtime_module("runtime.capability_policy")
    fallback_reason = "visual bundle disabled by policy"
    policy = _build_policy(
        module,
        supports_visual_bundle=False,
        max_visual_refs_per_paper=0,
        text_first_fallback_reason=fallback_reason,
        provider_config={"api_base": "https://provider-b.example/v1", "model": "different-model"},
    )
    decision = _resolve_decision(
        module,
        policy,
        provider_config={"api_base": "https://provider-c.example/v1", "model": "another-model"},
    )
    decision_text = "\n".join(f"{key}={value}" for key, value in sorted(decision.items())).lower()

    assert fallback_reason in decision_text
    assert "api_base" not in decision_text
    assert "model" not in decision_text
