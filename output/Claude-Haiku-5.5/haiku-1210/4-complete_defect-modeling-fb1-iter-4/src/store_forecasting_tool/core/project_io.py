"""JSON persistence for store projects (stored under src/data/projects/)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from ..config import PROJECTS_DIR
from .project_models import Project


def _slug(name: str) -> str:
    slug = re.sub(r"[^\w\-.]+", "_", str(name), flags=re.UNICODE).strip("._")
    return slug or "project"


def project_file_path(name: str) -> Path:
    """Default JSON path for a project name inside the projects directory."""
    return PROJECTS_DIR / f"{_slug(name)}.json"


def list_project_files() -> List[Path]:
    """Return all project JSON files in the projects directory."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project to JSON. Relative file names are placed in the projects directory."""
    if path is None:
        target = project_file_path(project.name)
    else:
        target = Path(path)
        if not target.is_absolute() and target.parent == Path("."):
            target = PROJECTS_DIR / target
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, indent=2, ensure_ascii=False)
    return target


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    given = Path(path_or_name)
    candidates = [
        given,
        PROJECTS_DIR / given.name,
        PROJECTS_DIR / (given.name if given.suffix == ".json" else f"{given.name}.json"),
    ]
    found = None
    for candidate in candidates:
        if candidate.is_file():
            found = candidate
            break
    if found is None:
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with found.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(found)
    return project
