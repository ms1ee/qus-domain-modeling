"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"
PROJECT_FILE_SUFFIX = ".json"

PathLike = Union[str, Path]


def sanitize_file_stem(name: str) -> str:
    """Turn a project name into a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Default JSON file path for a project name inside PROJECTS_DIR."""
    return PROJECTS_DIR / f"{sanitize_file_stem(name)}{PROJECT_FILE_SUFFIX}"


def save_project(project: Project, path: Optional[PathLike] = None) -> Path:
    """Save a project to JSON and return the written file path."""
    now = datetime.now()
    if project.created_at is None:
        project.created_at = now
    project.last_modified_at = now

    if path is not None:
        target = Path(path)
    elif project.file_path:
        target = Path(project.file_path)
    else:
        target = project_file_path(project.name)

    target.parent.mkdir(parents=True, exist_ok=True)
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def create_project(project: Project, overwrite: bool = False) -> Path:
    """Create a new project file; refuses to overwrite unless ``overwrite`` is True."""
    target = project_file_path(project.name)
    if target.exists() and not overwrite:
        raise FileExistsError(f"Project file already exists: {target}")
    return save_project(project, target)


def load_project(path: PathLike) -> Project:
    """Load a project from a JSON file.

    A bare file name that is not found relative to the working directory is
    looked up inside PROJECTS_DIR.
    """
    target = Path(path)
    if not target.exists() and not target.is_absolute():
        candidate = PROJECTS_DIR / target
        if candidate.exists():
            target = candidate
    if not target.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(target)
    return project


def list_project_files() -> list[Path]:
    """List all project JSON files in PROJECTS_DIR, sorted by name."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob(f"*{PROJECT_FILE_SUFFIX}"))
