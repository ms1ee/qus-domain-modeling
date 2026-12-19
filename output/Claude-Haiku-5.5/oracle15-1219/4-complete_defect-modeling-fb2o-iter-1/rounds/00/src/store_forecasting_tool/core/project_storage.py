"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

# core/ -> store_forecasting_tool/ -> src/ ; data lives in src/data/projects
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _file_name(project_name: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", project_name.strip()) or "project"
    return f"{safe}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    project.touch()
    path = target_dir / _file_name(project.name)
    project.file_path = str(path)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or a project name stored in PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if not candidate.is_file():
        by_name = PROJECTS_DIR / _file_name(str(path_or_name))
        if by_name.is_file():
            candidate = by_name
        else:
            raise FileNotFoundError(f"Project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of stored project files."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.is_dir():
        return []
    return sorted(p.stem for p in target_dir.glob("*.json"))
