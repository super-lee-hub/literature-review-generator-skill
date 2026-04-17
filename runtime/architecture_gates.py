from __future__ import annotations

from dataclasses import dataclass, field
import io
from pathlib import Path
import tokenize
from typing import Iterable, Iterator, Sequence


DEFAULT_CANONICAL_SCAN_ROOTS: tuple[str, ...] = (".codex/skills", "runtime")
DEFAULT_EXCLUDED_SCAN_ROOTS: tuple[str, ...] = (
    "tests",
    "gui",
    "runtime/legacy_compat.py",
    "services/workflow_facade.py",
    "services/job_runner.py",
    "services/configuration_service.py",
    "services/environment_service.py",
    "main.py",
    "ai_interface.py",
    "setup_wizard.py",
)

DEFAULT_FORBIDDEN_PATTERNS: tuple[str, ...] = (
    "main.dispatch_command",
    "import main as legacy_main",
    "from main import dispatch_command",
    "_call_ai_api(",
    "get_summary_from_ai(",
    "get_summary_from_ai_with_fallback(",
    "get_concept_analysis(",
    "detect_multimodal_capability(",
)


def _normalize_relpath(value: str) -> str:
    return value.replace("\\", "/").strip("./")


@dataclass(frozen=True)
class ArchitectureGateScope:
    """Defines where canonical architecture-gate scans do and do not apply."""

    canonical_roots: tuple[str, ...] = DEFAULT_CANONICAL_SCAN_ROOTS
    excluded_roots: tuple[str, ...] = DEFAULT_EXCLUDED_SCAN_ROOTS
    extra_canonical_roots: tuple[str, ...] = field(default_factory=tuple)

    def canonical_prefixes(self) -> tuple[str, ...]:
        roots = [_normalize_relpath(item) for item in (*self.canonical_roots, *self.extra_canonical_roots)]
        return tuple(dict.fromkeys(item for item in roots if item))

    def excluded_prefixes(self) -> tuple[str, ...]:
        roots = [_normalize_relpath(item) for item in self.excluded_roots]
        return tuple(dict.fromkeys(item for item in roots if item))

    def is_scannable(self, relative_path: str) -> bool:
        rel = _normalize_relpath(relative_path)
        if not rel:
            return False

        for prefix in self.excluded_prefixes():
            if rel == prefix or rel.startswith(f"{prefix}/"):
                return False

        for prefix in self.canonical_prefixes():
            if rel == prefix or rel.startswith(f"{prefix}/"):
                return True
        return False


def build_architecture_gate_scope(
    *,
    repo_root: str | Path | None = None,
    canonical_packages: Sequence[str] = (),
) -> ArchitectureGateScope:
    """Factory used by tests and runtime commands."""
    _ = repo_root
    return ArchitectureGateScope(extra_canonical_roots=tuple(canonical_packages))


def collect_scannable_paths(
    repo_root: str | Path,
    *,
    scope: ArchitectureGateScope | None = None,
    suffixes: Sequence[str] = (".py", ".md"),
) -> list[Path]:
    base = Path(repo_root)
    active_scope = scope or ArchitectureGateScope()
    collected: list[Path] = []
    for path in _iter_repo_files(base, suffixes=suffixes):
        relative = path.relative_to(base).as_posix()
        if active_scope.is_scannable(relative):
            collected.append(path)
    return collected


def scan_paths_for_forbidden_patterns(
    paths: Iterable[Path],
    *,
    forbidden_patterns: Sequence[str] = DEFAULT_FORBIDDEN_PATTERNS,
) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="utf-8", errors="replace")
        searchable_text = _strip_python_strings_and_comments(text) if path.suffix.lower() == ".py" else text
        for pattern in forbidden_patterns:
            if pattern in searchable_text:
                findings.append((path.as_posix(), pattern))
    return findings


def _iter_repo_files(base: Path, *, suffixes: Sequence[str]) -> Iterator[Path]:
    ignored = {".git", ".omx", ".pytest_cache", ".ruff_cache", ".mypy_cache", "__pycache__", "venv"}
    allowed_suffixes = {item.lower() for item in suffixes}
    for path in base.rglob("*"):
        if not path.is_file():
            continue
        if any(part in ignored for part in path.parts):
            continue
        if path.suffix.lower() not in allowed_suffixes:
            continue
        yield path


def _strip_python_strings_and_comments(text: str) -> str:
    cleaned: list[str] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type in {tokenize.STRING, tokenize.COMMENT}:
                cleaned.append(" ")
            else:
                cleaned.append(token.string)
    except tokenize.TokenError:
        return text
    return " ".join(cleaned)
