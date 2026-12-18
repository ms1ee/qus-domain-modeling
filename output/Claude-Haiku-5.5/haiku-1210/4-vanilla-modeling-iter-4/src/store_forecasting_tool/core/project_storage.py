"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project


PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def safe_file_stem(name: str) -> str:
    """Convert a store name into a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def project_file_path(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path used to store a project."""
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{safe_file_stem(project.name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    project.last_modified_at = datetime.now()
    project.file_path = str(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(file_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    path = Path(file_path)
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List all project JSON files in the projects directory."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(base.glob("*.json"))
