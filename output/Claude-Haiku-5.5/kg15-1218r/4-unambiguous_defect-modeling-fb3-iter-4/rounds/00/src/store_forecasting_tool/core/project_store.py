"""Save and load project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Union

from ..core.project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def default_project_path(project: Project) -> Path:
    """Default JSON file location for a project."""
    return PROJECTS_DIR / f"{project.name}.json"


def resolve_project_path(path_text: str) -> Path:
    """Resolve a user-supplied name or path to a project JSON path."""
    path = Path(path_text.strip()).expanduser()
    if not path.is_absolute() and not path.exists():
        path = PROJECTS_DIR / path
    if path.suffix.lower() != ".json":
        path = Path(str(path) + ".json")
    return path


def save_project(project: Project, path: Union[str, Path, None] = None) -> Path:
    """Write the project to JSON and return the written path."""
    target = Path(path) if path is not None else default_project_path(project)
    if target.suffix.lower() != ".json":
        target = Path(str(target) + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now()
    project.file_path = str(target.resolve())
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Project file not found: {source}")
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(source.resolve())
    return project


def list_project_files() -> List[Path]:
    """List the JSON project files currently stored."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
