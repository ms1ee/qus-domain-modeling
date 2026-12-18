"""Saving and loading project files (JSON) under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write a project to ``<projects dir>/<name>.json`` and return the file path."""
    base = Path(directory) if directory else PROJECTS_DIR
    base.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name, base)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project given either a JSON file path or a project name."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
        if not path.is_file():
            raise FileNotFoundError(f"Project file not found: {name_or_path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Project file {path} is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError(f"Project file {path} must contain a JSON object.")
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.is_dir():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
