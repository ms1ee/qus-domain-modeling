"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"


def project_file_name(name: str) -> str:
    """Return a filesystem-safe JSON file name for a project name."""
    safe = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return f"{safe or 'project'}.json"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / project_file_name(project.name)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project from a JSON file path or from a project name inside the projects directory."""
    candidate = Path(path_or_name)
    if not candidate.is_file():
        target_dir = Path(directory) if directory else PROJECTS_DIR
        candidate = target_dir / project_file_name(str(path_or_name))
    if not candidate.is_file():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"invalid project file format: {candidate}")
    return Project.from_dict(data)


def list_projects(directory: str | Path | None = None) -> list[str]:
    """Return the names (file stems) of all saved projects."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(path.stem for path in target_dir.glob("*.json"))
