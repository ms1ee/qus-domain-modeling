"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from .project_models import Project
from .settings import PROJECTS_DIR


def _slugify(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", name).strip("_")
    return slug or "project"


def _resolve_directory(directory: Optional[Path]) -> Path:
    return Path(directory) if directory is not None else PROJECTS_DIR


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = _resolve_directory(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    if project.file_path:
        path = Path(project.file_path)
    else:
        path = target_dir / f"{_slugify(project.name)}.json"
    project.touch()
    project.file_path = str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"project file not found: {file_path}")
    with open(file_path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid project JSON in {file_path}: {exc}") from exc
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: Optional[Path] = None) -> List[Path]:
    """List JSON project files in the projects directory."""
    target_dir = _resolve_directory(directory)
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
