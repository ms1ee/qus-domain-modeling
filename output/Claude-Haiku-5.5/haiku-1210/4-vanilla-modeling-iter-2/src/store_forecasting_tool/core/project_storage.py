"""Storage of project JSON files under src/data/projects/."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def sanitize_file_stem(name: str) -> str:
    """Turn a project name into a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", str(name)).strip("_")
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Default JSON file path of a project with the given name."""
    return PROJECTS_DIR / f"{sanitize_file_stem(name)}.json"


def list_project_files() -> List[Path]:
    """List all project JSON files in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project; defaults to ``src/data/projects/<name>.json``."""
    target = Path(path) if path is not None else project_file_path(project.name)
    return project.save_json(target)


def create_project(project: Project) -> Path:
    """Create a new project file in the projects directory."""
    return save_project(project)


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a path or from a project name stored in the projects directory."""
    candidate = Path(path_or_name)
    if candidate.exists():
        return Project.load_json(candidate)
    by_name = project_file_path(str(path_or_name))
    if by_name.exists():
        return Project.load_json(by_name)
    raise FileNotFoundError(f"Project not found: {path_or_name}")
