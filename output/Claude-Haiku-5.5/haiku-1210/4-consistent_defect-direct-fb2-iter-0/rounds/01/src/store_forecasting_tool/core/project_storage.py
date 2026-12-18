"""Load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir() -> Path:
    """Create the projects directory if needed and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def project_file_path(name: str) -> Path:
    """Return the JSON path for a project name."""
    return PROJECTS_DIR / f"{name}.json"


def save_project(project: Project) -> Path:
    """Write the project to src/data/projects/<name>.json and return the path."""
    ensure_projects_dir()
    path = project_file_path(project.name)
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def load_project(name_or_path: str) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(name_or_path.strip())
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_project_names() -> List[str]:
    """Return the names of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
