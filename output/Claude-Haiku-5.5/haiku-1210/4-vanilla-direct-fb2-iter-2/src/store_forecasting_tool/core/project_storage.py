"""Create, load, save and list JSON project files under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import Project

# src/store_forecasting_tool/core/project_storage.py -> src/data/projects
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    if not stem:
        raise ValueError("Project name must contain at least one valid character.")
    return stem


def ensure_projects_dir() -> Path:
    """Create the projects directory if it does not exist and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return ensure_projects_dir() / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Union[str, Path, None] = None) -> Path:
    """Save a project to JSON and return the written file path."""
    target = Path(path) if path is not None else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        source = candidate
    else:
        source = PROJECTS_DIR / f"{_safe_stem(str(name_or_path))}.json"
        if not source.is_file():
            raise FileNotFoundError(f"Project not found: {name_or_path}")
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid project file: {source}")
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
