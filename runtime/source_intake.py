from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

from file_finder import create_file_index, find_pdf
from runtime.stage_contracts import SourceBundle, build_source_bundle
from zotero_parser import parse_zotero_report


def build_direct_source_bundle(*, project_name: str, pdf_folder: str) -> SourceBundle:
    folder = Path(pdf_folder)
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"PDF folder not found: {pdf_folder}")

    papers: List[Dict[str, Any]] = []
    for path in sorted(folder.rglob("*.pdf")):
        papers.append(
            {
                "title": path.stem,
                "authors": [],
                "year": "",
                "journal": "",
                "pdf_path": str(path.resolve()),
                "attachments": [str(path.resolve())],
            }
        )

    return build_source_bundle(
        source_mode="direct",
        project_name=project_name,
        papers=papers,
        source_snapshot={"pdf_folder": str(folder.resolve())},
    )


def build_zotero_source_bundle(*, project_name: str, zotero_report: str, library_path: str) -> SourceBundle:
    papers = [dict(item) for item in parse_zotero_report(zotero_report)]
    if not papers:
        raise ValueError(f"No papers parsed from Zotero report: {zotero_report}")

    file_index = create_file_index(library_path)
    for paper in papers:
        pdf_path = find_pdf(dict(paper), library_path, file_index)
        if pdf_path:
            paper["pdf_path"] = os.path.abspath(pdf_path)

    return build_source_bundle(
        source_mode="zotero",
        project_name=project_name,
        papers=papers,
        source_snapshot={
            "zotero_report": str(Path(zotero_report).resolve()),
            "library_path": str(Path(library_path).resolve()),
        },
    )
