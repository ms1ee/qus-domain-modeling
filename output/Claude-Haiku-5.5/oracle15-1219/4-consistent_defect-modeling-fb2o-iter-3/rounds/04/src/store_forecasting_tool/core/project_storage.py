"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional
from datetime import datetime

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    project.updated_at = datetime.now()
    project.file_path = str(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name, directory: Optional[Path] = None) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    base = Path(directory) if directory else PROJECTS_DIR
    raw = str(path_or_name).strip()
    candidates = [
        Path(raw),
        base / f"{raw}.json",
        base / _safe_filename(raw) / "",
        base / _safe_filename(raw).replace(" ", "_") += "" if False else base / f"{_safe_filename(raw)}.json",
    ]
    chosen = None
    for candidate in candidates[:2] + [candidates[3]]:
        if candidate.is_file():
            chosen = candidate
            break
    if chosen is None:
        raise FileNotFoundError(f"Project file not found: {raw}")
    with open(chosen, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(chosen)
    return project


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """List the names of saved project files."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
