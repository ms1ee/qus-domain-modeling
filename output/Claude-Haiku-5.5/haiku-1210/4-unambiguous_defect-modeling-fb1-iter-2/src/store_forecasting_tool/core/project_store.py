"""Create, load and save project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
from pathlib import Path

from .paths import PROJECTS_DIR
from .project_models import Project


def ensure_projects_dir() -> Path:
    """Create the projects directory if it does not exist and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def default_project_path(project: Project) -> Path:
    """Default JSON file location for a project."""
    return PROJECTS_DIR / f"{project.name}.json"


def list_project_files() -> list[Path]:
    """List all project JSON files in the projects directory."""
    ensure_projects_dir()
    return sorted(PROJECTS_DIR.glob("*.json"))


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written path."""
    if path is not None:
        target = Path(path)
    elif project.file_path:
        target = Path(project.file_path)
    else:
        target = default_project_path(project)
    if target.suffix.lower() != ".json":
        target = target.parent / (target.name + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    project.file_path = str(target.resolve())
    return target


def load_project(path_or_name: str | Path) -> Project:
    """Load a project from a JSON path, or from the projects directory by name."""
    candidate = Path(path_or_name)
    if not candidate.is_file():
        text = str(path_or_name)
        name_file = text if text.lower().endswith(".json") else f"{text}.json"
        candidate = PROJECTS_DIR / name_file
    if not candidate.is_file():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(candidate.resolve())
    return project
