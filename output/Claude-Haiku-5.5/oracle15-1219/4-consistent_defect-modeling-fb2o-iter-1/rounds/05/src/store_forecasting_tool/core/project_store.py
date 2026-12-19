"""Create, load and save project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def sanitize_name(name: str) -> str:
    """Turn a project name into a safe file name stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return cleaned or "project"


def default_path_for(name: str) -> Path:
    """Default JSON file location for a project name."""
    return PROJECTS_DIR / f"{sanitize_name(name)}.json"


def save_project(project: Project, path: object = None) -> Path:
    """Save a project as JSON. Returns the absolute path of the written file."""
    target = Path(path) if path is not None else default_path_for(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now()
    target = target.resolve()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path_or_name: object) -> Project:
    """Load a project from a JSON file path or from a project name in PROJECTS_DIR."""
    candidate = Path(str(path_or_name))
    if not candidate.exists():
        alternative = default_path_for(str(path_or_name))
        if alternative.exists():
            candidate = alternative
        else:
            raise FileNotFoundError(f"project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(candidate.resolve())
    return project


def list_projects() -> List[Path]:
    """List saved project files in PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
