"""Create, load and save project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def sanitize_filename(name: str) -> str:
    """Make a safe file-name stem from a project name (Unicode letters are kept)."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{sanitize_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON path, or from a project name inside PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if candidate.exists() and candidate.is_file():
        path = candidate
    else:
        path = PROJECTS_DIR / f"{sanitize_filename(str(path_or_name))}.json"
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names of saved project files."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(p.stem for p in target_dir.glob("*.json"))
