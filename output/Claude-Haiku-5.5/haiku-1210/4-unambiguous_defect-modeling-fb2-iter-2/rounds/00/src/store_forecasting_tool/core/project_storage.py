"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def get_projects_dir(directory: Optional[str | Path] = None) -> Path:
    """Return the projects directory, creating it when needed."""
    path = Path(directory) if directory else PROJECTS_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return stem or "project"


def save_project(project: Project, directory: Optional[str | Path] = None) -> Path:
    """Write the project to a JSON file and return its path.

    If no directory is given and the project already has a file path, the file is overwritten in place.
    """
    if directory is None and project.file_path:
        target = Path(project.file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        target = get_projects_dir(directory) / f"{_safe_file_stem(project.name)}.json"
    project.mark_updated()
    project.file_path = str(target)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Project file has an invalid structure: {file_path}")
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: Optional[str | Path] = None) -> list[Path]:
    """List JSON project files in the projects directory."""
    return sorted(get_projects_dir(directory).glob("*.json"))
