"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project

INVALID_NAME_CHARS = set('\\/:*?"<>|')


def _check_name(name: str) -> None:
    if not str(name).strip():
        raise ValueError("Project name must not be empty.")
    bad = INVALID_NAME_CHARS.intersection(str(name))
    if bad:
        raise ValueError(f"Project name contains invalid characters: {''.join(sorted(bad))}")


def project_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path for a project name."""
    _check_name(name)
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{name}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name (from PROJECTS_DIR) or by explicit file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
