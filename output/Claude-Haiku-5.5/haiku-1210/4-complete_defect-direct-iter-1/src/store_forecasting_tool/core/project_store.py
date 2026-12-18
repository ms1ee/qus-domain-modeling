"""Saving and loading project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from ..config import PROJECTS_DIR
from .project_models import Project


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-. ]", "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return PROJECTS_DIR / f"{_safe_file_stem(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Defaults to PROJECTS_DIR/<name>.json."""
    target = Path(path) if path is not None else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, indent=2, ensure_ascii=False)
    return target


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON path or from a project name in PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name))
        if not candidate.exists() and candidate.suffix == ".json":
            candidate = PROJECTS_DIR / Path(str(path_or_name)).name
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
