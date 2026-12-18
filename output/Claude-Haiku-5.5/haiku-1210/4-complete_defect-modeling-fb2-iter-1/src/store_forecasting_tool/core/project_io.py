"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir() -> Path:
    """Create the projects directory if needed and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem or "project"


def default_project_path(name: str) -> Path:
    """Default JSON location for a project called ``name``."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def resolve_project_path(path_or_name: Union[str, Path]) -> Path:
    """Resolve a user supplied path or project name to a JSON file path."""
    candidate = Path(path_or_name)
    if candidate.is_absolute() or candidate.parent != Path("."):
        target = candidate
    else:
        target = PROJECTS_DIR / candidate.name
    if target.suffix == "":
        target = target.with_suffix(".json")
    return target


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Write a project to JSON and return the written path."""
    ensure_projects_dir()
    target = resolve_project_path(path) if path else default_project_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file (path or bare file name in the projects directory)."""
    target = resolve_project_path(path_or_name)
    if not target.exists():
        raise FileNotFoundError(f"project file not found: {target}")
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(target)
    return project


def list_projects() -> List[Path]:
    """List the JSON project files stored in the projects directory."""
    ensure_projects_dir()
    return sorted(PROJECTS_DIR.glob("*.json"))
