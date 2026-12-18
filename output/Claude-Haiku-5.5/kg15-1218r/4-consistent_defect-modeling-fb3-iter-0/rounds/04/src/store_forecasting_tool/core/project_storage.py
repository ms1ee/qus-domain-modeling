"""Create, load, save and list project files stored as JSON."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir() -> Path:
    """Create the projects directory if needed and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE)
    return cleaned.strip("_") or "project"


def save_project(project: Project, file_path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    if file_path is None:
        ensure_projects_dir()
        path = PROJECTS_DIR / f"{_safe_filename(project.name)}.json"
    else:
        path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    project.updated_at = datetime.now().isoformat(timespec="seconds")
    project.file_path = str(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(file_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_project_files() -> List[Path]:
    """Return all project JSON files in the projects directory."""
    ensure_projects_dir()
    return sorted(PROJECTS_DIR.glob("*.json"))
