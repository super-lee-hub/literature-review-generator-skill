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


def _find_symbol(module: Any, *names: str) -> Any:
    for name in names:
        if hasattr(module, name):
            return getattr(module, name)
    available = ", ".join(sorted(name for name in dir(module) if not name.startswith("_")))
    raise AssertionError(f"expected one of {names!r} in {module.__name__}; available={available}")


def _serialize(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return value.to_dict()
    if hasattr(value, "model_dump") and callable(value.model_dump):
        return value.model_dump()
    if is_dataclass(value):
        return asdict(value)
    raise AssertionError(f"cannot serialize {type(value)!r}; expected dict/dataclass/to_dict/model_dump")


def _maybe_validate(value: Any) -> None:
    validator = getattr(value, "validate", None)
    if callable(validator):
        validator()


def _construct(cls: type[Any], candidate_values: dict[str, Any]) -> Any:
    signature = inspect.signature(cls)
    kwargs: dict[str, Any] = {}
    for name, parameter in signature.parameters.items():
        if name == "self":
            continue
        if name in candidate_values:
            kwargs[name] = candidate_values[name]
            continue
        if parameter.default is inspect._empty:
            raise AssertionError(f"missing supported value for required parameter {name!r} on {cls.__name__}")
    return cls(**kwargs)


def test_job_spec_validates_and_serializes_canonical_stage_requests() -> None:
    module = _import_runtime_module("runtime.job_spec")
    job_spec_cls = _find_symbol(module, "JobSpec")
    source_spec_cls = _find_symbol(module, "SourceSpec")
    source_spec = _construct(
        source_spec_cls,
        {
            "mode": "direct",
            "pdf_folder": "D:/papers",
            "zotero_report": "",
            "library_path": "",
        },
    )

    job_spec = _construct(
        job_spec_cls,
        {
            "project_name": "demo-project",
            "source": source_spec,
            "output_base_dir": "D:/output",
            "canonical_runtime_packages": ("runtime_extra",),
            "metadata": {"requested_stages": ["analyze", "outline", "review", "validate"]},
        },
    )
    _maybe_validate(job_spec)
    payload = _serialize(job_spec)

    assert payload.get("project_name") == "demo-project"
    assert payload.get("source", {}).get("mode") == "direct"
    assert payload.get("source", {}).get("pdf_folder") == "D:/papers"
    assert payload.get("canonical_runtime_packages") == ["runtime_extra"]
    assert payload.get("metadata", {}).get("requested_stages") == ["analyze", "outline", "review", "validate"]


def test_job_spec_rejects_noncanonical_stage_names() -> None:
    module = _import_runtime_module("runtime.job_spec")
    job_spec_cls = _find_symbol(module, "JobSpec")
    source_spec_cls = _find_symbol(module, "SourceSpec")

    with pytest.raises((AssertionError, TypeError, ValueError)):
        invalid_source = _construct(
            source_spec_cls,
            {
                "mode": "pdf_folder",
                "pdf_folder": "D:/papers",
                "zotero_report": "",
                "library_path": "",
            },
        )
        job_spec = _construct(
            job_spec_cls,
            {
                "project_name": "demo-project",
                "source": invalid_source,
                "metadata": {"requested_stages": ["analyze", "legacy_cli"]},
            },
        )
        _maybe_validate(job_spec)


def test_stage_contract_helpers_round_trip_source_bundle_and_paper_work_item() -> None:
    module = _import_runtime_module("runtime.stage_contracts")
    paper_work_item_cls = _find_symbol(module, "PaperWorkItem")
    source_bundle_cls = _find_symbol(module, "SourceBundle")

    paper_work_item = _construct(
        paper_work_item_cls,
        {
            "paper_info": {
                "title": "A Runtime Contract Paper",
                "authors": ["Example, A."],
                "pdf_path": "D:/papers/paper-001.pdf",
            },
            "source_descriptor": {
                "canonical_paper_key": "paper-001",
                "source_paper_id": "paper-001",
                "source_mode": "direct",
                "source_pdf": "D:/papers/paper-001.pdf",
            },
            "source_mode": "direct",
            "canonical_paper_key": "paper-001",
            "source_paper_id": "paper-001",
            "source_pdf": "D:/papers/paper-001.pdf",
        },
    )
    _maybe_validate(paper_work_item)
    paper_payload = _serialize(paper_work_item)

    source_bundle = _construct(
        source_bundle_cls,
        {
            "source_mode": "direct",
            "project_name": "demo-project",
            "paper_work_items": [paper_work_item],
            "source_snapshot": {"pdf_folder": "D:/papers"},
        },
    )
    _maybe_validate(source_bundle)
    bundle_payload = _serialize(source_bundle)

    assert paper_payload.get("canonical_paper_key") == "paper-001"
    assert paper_payload.get("source_paper_id") == "paper-001"
    assert paper_payload.get("source_mode") == "direct"
    assert bundle_payload.get("source_mode") == "direct"
    assert bundle_payload.get("paper_work_items")
