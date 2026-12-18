"""Create, save, load and list project files stored as JSON under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return stem or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path used for a project with the given name."""
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    project.touch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    project.file_path = str(path.resolve())
    return path


def load_project(path_or_name: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path, or from a project name inside the projects directory."""
    path = Path(path_or_name)
    if not path.exists():
        candidate = project_file_path(str(path_or_name), directory)
        if candidate.exists():
            path = candidate
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    data = json.loads(path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(path.resolve())
    return project


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List saved project files."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(base.glob("*.json"))
