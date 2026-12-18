"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .project_models import Project

PROJECTS_DIR: Path = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir() -> Path:
    """Create the projects directory if needed and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def safe_file_stem(name: str) -> str:
    """Turn a project name into a filesystem-safe file stem."""
    stem = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return stem or "project"


def save_project(project: Project, file_name: str | None = None) -> Path:
    """Save a project as JSON.

    If file_name is None, the file is stored as <project name>.json in PROJECTS_DIR.
    Relative file names are resolved against PROJECTS_DIR.
    Returns the path of the written file.
    """
    ensure_projects_dir()
    if file_name:
        target = Path(file_name)
        if not target.is_absolute():
            target = PROJECTS_DIR / target
        if target.suffix.lower() != ".json":
            target = target.with_name(target.name + ".json")
    else:
        target = PROJECTS_DIR / f"{safe_file_stem(project.name)}.json"

    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(file_path: str | Path) -> Project:
    """Load a project from a JSON file. Relative paths are also tried under PROJECTS_DIR."""
    path = Path(file_path)
    if not path.is_absolute() and not path.exists():
        candidate = PROJECTS_DIR / path
        if candidate.exists():
            path = candidate
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_project_files() -> list[Path]:
    """Return all project JSON files stored under PROJECTS_DIR, sorted by name."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
