"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .config import PROJECTS_DIR
from .project_models import Project


def sanitize_file_stem(name: str) -> str:
    """Convert a project name into a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def build_project_path(name: str) -> Path:
    """Return the default JSON path for a project name."""
    return PROJECTS_DIR / f"{sanitize_file_stem(name)}.json"


def list_project_files() -> list[Path]:
    """List JSON project files in the projects directory."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob("*.json"))


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project to JSON. Returns the path written."""
    project.touch()
    target = Path(path) if path else build_project_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    project.file_path = str(target)
    return target


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Project file not found: {source}")
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(source)
    return project
