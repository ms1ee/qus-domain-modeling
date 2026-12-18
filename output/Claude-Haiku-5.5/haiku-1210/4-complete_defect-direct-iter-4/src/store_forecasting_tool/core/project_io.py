"""Saving and loading project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import PROJECTS_DIR, Project


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-.]+", "_", str(name).strip())
    return stem or "project"


def project_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project to ``<PROJECTS_DIR>/<name>.json`` and return the path."""
    path = project_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def load_project(name_or_path: Union[str, Path],
                 directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project given either a project name or a path to a JSON file."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
