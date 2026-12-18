"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_\-]+", "_", name.strip())
    return stem or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> str:
    """Save the project as JSON and return the written file path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    if project.file_path:
        path = Path(project.file_path)
    else:
        path = target_dir / f"{_safe_file_stem(project.name)}.json"
    project.file_path = str(path)
    project.last_modified_at = datetime.now()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return str(path)


def load_project(path: str) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    with open(file_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("project file must contain a JSON object")
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(str(p) for p in target_dir.glob("*.json"))
