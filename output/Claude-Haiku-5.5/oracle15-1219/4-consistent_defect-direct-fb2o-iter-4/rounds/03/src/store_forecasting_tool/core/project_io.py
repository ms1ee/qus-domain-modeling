"""Load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .paths import PROJECTS_DIR
from .project_models import Project


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Path = PROJECTS_DIR) -> Path:
    """Save a project as ``<directory>/<name>.json`` and return the path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{_safe_name(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path, directory: Path = PROJECTS_DIR) -> Project:
    """Load a project by file path or by project name (stored in ``directory``)."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        path = Path(directory) / f"{_safe_name(str(name_or_path))}.json"
        if not path.exists():
            path = Path(directory) / candidate.name
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Path = PROJECTS_DIR) -> list[str]:
    """Return the names (file stems) of all saved projects."""
    directory = Path(directory)
    if not directory.exists():
        return []
    return sorted(p.stem for p in directory.glob("*.json"))
