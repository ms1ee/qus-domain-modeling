"""Saving and loading project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .paths import PROJECTS_DIR
from .project_models import Project


def sanitize_name(name: str) -> str:
    """Convert a project name into a safe file stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "untitled_store"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return PROJECTS_DIR / f"{sanitize_name(name)}.json"


def save_project(project: Project) -> Path:
    """Write the project to ``src/data/projects/<name>.json``."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name."""
    candidate = Path(name_or_path)
    if not candidate.is_file():
        candidate = project_file_path(str(name_or_path))
    if not candidate.is_file():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Project file must contain a JSON object")
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
