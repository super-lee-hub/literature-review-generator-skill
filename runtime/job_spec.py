from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, Literal


SourceMode = Literal["direct", "zotero"]


@dataclass(frozen=True)
class SourceSpec:
    mode: SourceMode
    pdf_folder: str = ""
    zotero_report: str = ""
    library_path: str = ""

    def validate(self) -> None:
        if self.mode == "direct":
            if not self.pdf_folder:
                raise ValueError("direct source mode requires pdf_folder")
            return
        if self.mode == "zotero":
            if not self.zotero_report:
                raise ValueError("zotero source mode requires zotero_report")
            if not self.library_path:
                raise ValueError("zotero source mode requires library_path")
            return
        raise ValueError(f"unsupported source mode: {self.mode}")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "SourceSpec":
        return cls(
            mode=str(payload.get("mode") or "direct"),
            pdf_folder=str(payload.get("pdf_folder") or ""),
            zotero_report=str(payload.get("zotero_report") or ""),
            library_path=str(payload.get("library_path") or ""),
        )


@dataclass(frozen=True)
class JobSpec:
    project_name: str
    source: SourceSpec
    output_base_dir: str = "output"
    run_validation: bool = True
    auto_apply_repairs: bool = False
    keep_legacy_projections: bool = True
    canonical_runtime_packages: tuple[str, ...] = field(default_factory=tuple)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not str(self.project_name or "").strip():
            raise ValueError("project_name is required")
        self.source.validate()
        requested_stages = self.metadata.get("requested_stages")
        if requested_stages is not None:
            allowed = {"analyze", "outline", "review", "validate", "source-intake"}
            invalid = [str(item) for item in requested_stages if str(item) not in allowed]
            if invalid:
                raise ValueError(f"unsupported requested_stages entries: {invalid}")

    def fingerprint_bundle(self) -> Dict[str, Any]:
        return {
            "project_name": self.project_name,
            "source": self.source.to_dict(),
            "run_validation": self.run_validation,
            "auto_apply_repairs": self.auto_apply_repairs,
            "keep_legacy_projections": self.keep_legacy_projections,
        }

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["source"] = self.source.to_dict()
        payload["canonical_runtime_packages"] = list(self.canonical_runtime_packages)
        return payload

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "JobSpec":
        return cls(
            project_name=str(payload.get("project_name") or ""),
            source=SourceSpec.from_dict(dict(payload.get("source") or {})),
            output_base_dir=str(payload.get("output_base_dir") or "output"),
            run_validation=bool(payload.get("run_validation", True)),
            auto_apply_repairs=bool(payload.get("auto_apply_repairs", False)),
            keep_legacy_projections=bool(payload.get("keep_legacy_projections", True)),
            canonical_runtime_packages=tuple(str(item) for item in payload.get("canonical_runtime_packages", []) if str(item).strip()),
            metadata=dict(payload.get("metadata") or {}),
        )


def load_job_spec(path: str | Path) -> JobSpec:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    job_spec = JobSpec.from_dict(payload)
    job_spec.validate()
    return job_spec


def save_job_spec(path: str | Path, job_spec: JobSpec) -> None:
    job_spec.validate()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(job_spec.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
