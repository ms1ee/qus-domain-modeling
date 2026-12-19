"""JSON project persistence under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

# core/project_io.py -> parents[0]=core, [1]=store_forecasting_tool, [2]=src
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_dir(directory: Optional[Union[str, Path]] = None) -> Path:
    target = Path(directory) if directory else PROJECTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-.]+", "_", name.strip())
    return stem or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path used for a project name."""
    return _resolve_dir(directory) / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    path = project_file_path(project.name, directory)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project by name (from the projects directory) or by explicit JSON path."""
    candidate = Path(str(name_or_path))
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid project file {path}: expected a JSON object.")
    try:
        return Project.from_dict(data)
    except TypeError as exc:
        raise ValueError(f"Invalid project file {path}: {exc}") from exc


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names of all saved projects."""
    return sorted(p.stem for p in _resolve_dir(directory).glob("*.json"))
