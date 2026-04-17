from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
from typing import Any, Iterable

import pytest


def _import_first_existing_module(*module_names: str):
    for module_name in module_names:
        try:
            if importlib.util.find_spec(module_name) is not None:
                return importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue
    pytest.skip(f"runtime architecture-gate helper not implemented yet: {module_names}")


def _find_callable(module: Any, *names: str):
    for name in names:
        candidate = getattr(module, name, None)
        if callable(candidate):
            return candidate
    available = ", ".join(sorted(name for name in dir(module) if not name.startswith("_")))
    raise AssertionError(f"expected one of {names!r} in {module.__name__}; available={available}")


def _flatten_strings(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (str, Path)):
        return [str(value)]
    if isinstance(value, dict):
        flattened: list[str] = []
        for item in value.values():
            flattened.extend(_flatten_strings(item))
        return flattened
    if isinstance(value, Iterable):
        flattened = []
        for item in value:
            flattened.extend(_flatten_strings(item))
        return flattened
    return [str(value)]


def _extract_scope_entries(scope: Any) -> tuple[list[str], list[str]]:
    if isinstance(scope, dict):
        include_values = (
            scope.get("include"),
            scope.get("includes"),
            scope.get("include_roots"),
            scope.get("include_globs"),
            scope.get("roots"),
            scope.get("paths"),
            scope.get("canonical_paths"),
        )
        exclude_values = (
            scope.get("exclude"),
            scope.get("excludes"),
            scope.get("exclude_roots"),
            scope.get("exclude_globs"),
            scope.get("ignored_paths"),
            scope.get("legacy_paths"),
        )
    else:
        include_values = (
            getattr(scope, "include", None),
            getattr(scope, "includes", None),
            getattr(scope, "include_roots", None),
            getattr(scope, "include_globs", None),
            getattr(scope, "roots", None),
            getattr(scope, "paths", None),
            getattr(scope, "canonical_paths", None),
            getattr(scope, "canonical_roots", None),
            getattr(scope, "extra_canonical_roots", None),
        )
        exclude_values = (
            getattr(scope, "exclude", None),
            getattr(scope, "excludes", None),
            getattr(scope, "exclude_roots", None),
            getattr(scope, "exclude_globs", None),
            getattr(scope, "ignored_paths", None),
            getattr(scope, "legacy_paths", None),
            getattr(scope, "excluded_roots", None),
        )
    include_entries = _flatten_strings(include_values)
    exclude_entries = _flatten_strings(exclude_values)
    assert include_entries, "scan scope should expose canonical include entries"
    return include_entries, exclude_entries


def _build_scope(module: Any, repo_root: Path, canonical_packages: list[str]) -> Any:
    factory = None
    for name in (
        "build_scan_scope",
        "build_architecture_gate_scope",
        "canonical_scan_scope",
        "default_scan_scope",
    ):
        candidate = getattr(module, name, None)
        if callable(candidate):
            factory = candidate
            break
    if factory is not None:
        try:
            return factory(repo_root=repo_root, canonical_packages=canonical_packages)
        except TypeError:
            try:
                return factory(root=repo_root, canonical_packages=canonical_packages)
            except TypeError:
                try:
                    return factory(repo_root, canonical_packages)
                except TypeError:
                    return factory(repo_root)

    scope_cls = getattr(module, "ArchitectureGateScope", None)
    if scope_cls is None:
        raise AssertionError(f"{module.__name__} should expose an architecture gate scope builder or ArchitectureGateScope")
    return scope_cls(extra_canonical_roots=tuple(canonical_packages))


def test_architecture_gate_scope_includes_only_canonical_runtime_surfaces() -> None:
    module = _import_first_existing_module(
        "runtime.architecture_gate",
        "runtime.architecture_gate_helpers",
        "runtime.architecture_gates",
    )
    scope = _build_scope(
        module,
        repo_root=Path("D:/repo-under-test"),
        canonical_packages=["runtime_extra", "services/canonical_runtime"],
    )
    include_entries, exclude_entries = _extract_scope_entries(scope)

    include_blob = "\n".join(include_entries).replace("\\", "/").lower()
    exclude_blob = "\n".join(exclude_entries).replace("\\", "/").lower()

    assert ".codex/skills" in include_blob
    assert "runtime" in include_blob
    assert "runtime_extra" in include_blob or "services/canonical_runtime" in include_blob

    assert "tests/" not in include_blob
    assert "main.py" not in include_blob
    assert "workflow_facade" not in include_blob
    assert "job_runner" not in include_blob

    assert "tests" in exclude_blob
    assert "services/workflow_facade.py" in exclude_blob
    assert "services/job_runner.py" in exclude_blob
    assert "services/configuration_service.py" in exclude_blob
    assert "services/environment_service.py" in exclude_blob
    assert "main.py" in exclude_blob
    assert "setup_wizard.py" in exclude_blob


def test_architecture_gate_scope_keeps_legacy_compatibility_paths_out_of_canonical_scan() -> None:
    module = _import_first_existing_module(
        "runtime.architecture_gate",
        "runtime.architecture_gate_helpers",
        "runtime.architecture_gates",
    )
    scope = _build_scope(module, repo_root=Path("D:/repo-under-test"), canonical_packages=[])
    include_entries, exclude_entries = _extract_scope_entries(scope)

    include_blob = "\n".join(include_entries).replace("\\", "/").lower()
    exclude_blob = "\n".join(exclude_entries).replace("\\", "/").lower()

    legacy_targets = [
        "runtime/legacy_compat.py",
        "ai_interface.py",
        "services/workflow_facade.py",
        "services/job_runner.py",
        "services/configuration_service.py",
        "services/environment_service.py",
        "setup_wizard.py",
    ]
    for target in legacy_targets:
        assert target not in include_blob

    assert "runtime/legacy_compat.py" in exclude_blob
    assert "ai_interface.py" in exclude_blob
    assert "services/workflow_facade.py" in exclude_blob
    assert "services/job_runner.py" in exclude_blob
    assert "services/configuration_service.py" in exclude_blob
    assert "services/environment_service.py" in exclude_blob
    assert "setup_wizard.py" in exclude_blob
    is_scannable = getattr(scope, "is_scannable", None)
    if callable(is_scannable):
        assert is_scannable("runtime/job_spec.py") is True
        assert is_scannable("runtime/legacy_compat.py") is False
        assert is_scannable("services/configuration_service.py") is False
        assert is_scannable("setup_wizard.py") is False
