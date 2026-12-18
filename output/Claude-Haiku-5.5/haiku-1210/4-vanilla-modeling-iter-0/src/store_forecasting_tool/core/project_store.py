"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path

from .project_models import Project, now_iso, safe_filename

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def project_file_path(name: str) -> Path:
    """Default JSON file location for a project name."""
    return PROJECTS_DIR / f"{safe_filename(name)}.json"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written path."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = now_iso()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(source)
    return project


def list_project_files() -> list[Path]:
    """List all stored project JSON files."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
