"""Saving and loading project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name.strip()).strip("_") or "project"


def project_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project to a JSON file and return its path."""
    path = project_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project by name (from the projects directory) or by explicit JSON path."""
    candidate = Path(name_or_path)
    if candidate.suffix == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    try:
        return Project.from_dict(data)
    except TypeError as exc:
        raise ValueError(f"Invalid project file {path}: {exc}") from exc


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names of stored projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
