"""Create, load and save project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.project_models import PROJECTS_DIR, Project

_UNSAFE_CHARS = re.compile(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+")


def ensure_projects_dir() -> Path:
    """Create the projects directory if needed and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    safe = _UNSAFE_CHARS.sub("_", str(name).strip()) or "project"
    return ensure_projects_dir() / f"{safe}.json"


def save_project(project: Project) -> Path:
    """Write a project to its JSON file and return the file path."""
    path = project_file_path(project.name)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(str(name_or_path).strip())
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path).strip())
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_names() -> list[str]:
    """Return the names (file stems) of all saved projects."""
    ensure_projects_dir()
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
