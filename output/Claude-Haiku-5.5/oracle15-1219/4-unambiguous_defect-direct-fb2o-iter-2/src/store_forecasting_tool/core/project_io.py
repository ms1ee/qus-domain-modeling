"""Create, save and load project files stored as JSON under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path for a project name (or ``name.json``)."""
    base = str(name)
    if base.lower().endswith(".json"):
        base = base[:-5]
    return PROJECTS_DIR / f"{_safe_stem(base)}.json"


def save_project(project: Project) -> Path:
    """Save a project to ``src/data/projects/<name>.json`` and return the path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str) -> Project:
    """Load a project by name (from the projects directory) or by file path."""
    candidate = Path(str(name_or_path))
    if candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
