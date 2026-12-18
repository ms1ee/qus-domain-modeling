"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return PROJECTS_DIR / f"{_safe_filename(name)}.json"


def save_project(project: Project, overwrite: bool = True) -> Path:
    """Save a project as JSON and return the file path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    if path.exists() and not overwrite:
        raise FileExistsError(f"Project file already exists: {path}")
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name (saved in the projects directory) or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_project_names() -> List[str]:
    """Return the names of stored project files (file stems)."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
