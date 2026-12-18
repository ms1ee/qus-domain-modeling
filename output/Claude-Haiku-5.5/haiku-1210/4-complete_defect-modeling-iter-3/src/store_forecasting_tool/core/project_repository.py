"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .config import PROJECTS_DIR
from .project_models import Project

PathLike = Union[str, Path]


def sanitize_file_stem(name: str) -> str:
    """Turn a project name into a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem.strip("_") or "project"


def default_project_path(project: Project) -> Path:
    return PROJECTS_DIR / f"{sanitize_file_stem(project.name)}.json"


def save_project(project: Project, path: Optional[PathLike] = None) -> Path:
    """Save a project as JSON. Returns the written path."""
    if path:
        target = Path(path)
    elif project.file_path:
        target = Path(project.file_path)
    else:
        target = default_project_path(project)
    target.parent.mkdir(parents=True, exist_ok=True)

    project.last_saved_at = datetime.now()
    project.file_path = str(target.resolve())
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: PathLike) -> Project:
    """Load a project from a JSON file (absolute path, or relative to the projects dir)."""
    source = Path(path)
    if not source.exists() and not source.is_absolute():
        source = PROJECTS_DIR / source
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(source.resolve())
    return project


def list_project_files() -> List[Path]:
    """List JSON project files in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
