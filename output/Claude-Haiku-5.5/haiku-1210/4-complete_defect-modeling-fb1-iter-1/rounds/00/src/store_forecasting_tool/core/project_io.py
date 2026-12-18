"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_directory(directory: Optional[Union[str, Path]]) -> Path:
    target = Path(directory) if directory else PROJECTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project to ``<directory>/<name>.json`` and return the path."""
    target_dir = _resolve_directory(directory)
    path = target_dir / f"{project.name}.json"
    project.last_modified_at = datetime.now()
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def resolve_project_path(path: Union[str, Path]) -> Path:
    """Resolve a user-supplied path, also looking inside the projects directory."""
    candidate = Path(path)
    if candidate.exists():
        return candidate
    options = [PROJECTS_DIR / candidate]
    if candidate.suffix == "":
        options.append(PROJECTS_DIR / f"{candidate.name}.json")
    for option in options:
        if option.exists():
            return option
    raise FileNotFoundError(f"project file not found: {path}")


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    resolved = resolve_project_path(path)
    with resolved.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(resolved)
    return project


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List saved project files."""
    target_dir = _resolve_directory(directory)
    return sorted(target_dir.glob("*.json"))
