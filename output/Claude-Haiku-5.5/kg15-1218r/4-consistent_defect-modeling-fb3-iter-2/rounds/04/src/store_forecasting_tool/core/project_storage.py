"""Saving and loading project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"


def safe_filename(name: str) -> str:
    """Turn a project name into a filesystem-safe base name."""
    cleaned = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name)).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{safe_filename(project.name)}.json"
    project.saved_at = datetime.now()
    project.file_path = str(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    with open(file_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List the JSON project files available in the projects directory."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
