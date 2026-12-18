"""Create, load and save project files (JSON) stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir() -> Path:
    """Create the projects directory if needed and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip(), flags=re.UNICODE).strip("_")
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    return PROJECTS_DIR / f"{safe_filename(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Returns the path written."""
    ensure_projects_dir()
    target = Path(path) if path is not None else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def create_project(project: Project, overwrite: bool = False) -> Path:
    """Create a new project file. Raises FileExistsError unless overwrite is True."""
    target = project_file_path(project.name)
    if target.exists() and not overwrite:
        raise FileExistsError(f"project file already exists: {target}")
    return save_project(project, target)


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name (stored under PROJECTS_DIR)."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    elif candidate.exists() and candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"project not found: {name_or_path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    ensure_projects_dir()
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
