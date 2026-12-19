"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    safe = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_") or "project"
    return PROJECTS_DIR / f"{safe}.json"


def save_project(project: Project) -> Path:
    """Save a project as JSON and return the written path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name (from the projects folder) or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
