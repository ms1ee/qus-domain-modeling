"""Save, load and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import PROJECTS_DIR, Project


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Default JSON path for a project name."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Write a project to JSON and return the written path."""
    if path is None:
        target = project_file_path(project.name)
    else:
        target = Path(path)
        if not target.is_absolute() and len(target.parts) == 1:
            target = PROJECTS_DIR / target
    if target.suffix.lower() != ".json":
        target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path_or_name: str | Path) -> Project:
    """Load a project from a JSON path, a file name inside the projects directory, or a store name."""
    candidate = Path(path_or_name)
    if not candidate.is_absolute() and len(candidate.parts) == 1:
        candidate = PROJECTS_DIR / candidate
    if candidate.suffix.lower() != ".json":
        candidate = candidate.with_suffix(".json")
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name))
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> list[Path]:
    """List JSON project files in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
