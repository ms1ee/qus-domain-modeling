"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import PROJECT_FORMAT, Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_dir(directory: Optional[Union[str, Path]]) -> Path:
    target = Path(directory) if directory else PROJECTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", (name or "").strip())
    return stem or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path used for a project name."""
    return _resolve_dir(directory) / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    project.file_path = str(path)
    project.format = PROJECT_FORMAT
    project.touch()
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name), directory)
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    target = _resolve_dir(directory)
    return sorted(p.stem for p in target.glob("*.json"))
