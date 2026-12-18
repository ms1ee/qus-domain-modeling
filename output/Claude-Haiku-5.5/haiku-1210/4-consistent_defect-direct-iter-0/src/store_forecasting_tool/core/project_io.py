"""Save and load project files (JSON) under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_directory(directory: Optional[Path]) -> Path:
    target = Path(directory) if directory is not None else PROJECTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path used for a project name."""
    return _resolve_directory(directory) / f"{name}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Write the project to ``<projects dir>/<name>.json`` and return the path."""
    path = project_file_path(project.name, directory)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, indent=2, ensure_ascii=False)
    return path


def load_project(name_or_path: str, directory: Optional[Path] = None) -> Project:
    """Load a project by name (from the projects directory) or by explicit path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" or candidate.exists():
        path = candidate
    else:
        path = project_file_path(name_or_path, directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """Return the names of all saved projects."""
    target = _resolve_directory(directory)
    return sorted(path.stem for path in target.glob("*.json"))
