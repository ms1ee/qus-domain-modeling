"""Saving and loading project files in JSON format."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"

_UNSAFE_CHARS = re.compile(r'[\\/:*?"<>|]+')


def safe_file_stem(name: str) -> str:
    """Convert a project name into a filesystem-safe file stem."""
    cleaned = _UNSAFE_CHARS.sub("_", str(name).strip())
    return cleaned or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{safe_file_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project to ``<projects dir>/<name>.json`` and return the path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(
    name_or_path: Union[str, Path],
    directory: Optional[Union[str, Path]] = None,
) -> Project:
    """Load a project either from an explicit JSON path or by project name."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")

    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid project file (expected a JSON object): {path}")
    try:
        return Project.from_dict(data)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid project file {path}: {exc}") from exc


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names of all saved projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
