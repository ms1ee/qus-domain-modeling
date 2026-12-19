"""JSON project file persistence under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..config import PROJECTS_DIR
from .project_models import Project


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name)).strip("_")
    return stem or "project"


def ensure_projects_dir() -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def default_project_path(project: Project) -> Path:
    return ensure_projects_dir() / f"{_safe_file_stem(project.name)}.json"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Write the project to JSON. Returns the written file path."""
    if path is not None:
        target = Path(path)
    elif project.file_path:
        target = Path(project.file_path)
    else:
        target = default_project_path(project)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    project.file_path = str(target.resolve())
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"project file not found: {source}")
    with source.open("r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid project JSON in {source}: {exc}") from exc
    project = Project.from_dict(data)
    project.file_path = str(source.resolve())
    return project


def list_project_files() -> list[Path]:
    return sorted(ensure_projects_dir().glob("*.json"))
