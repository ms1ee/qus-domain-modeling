"""Loading and saving project files in JSON format."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from ..paths import PROJECTS_DIR
from .project_models import Project


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return cleaned or "project"


def default_project_path(project: Project) -> Path:
    """Default JSON location for a project under src/data/projects/."""
    return PROJECTS_DIR / f"{_safe_filename(project.name)}.json"


def save_project(project: Project, path: Optional[Path] = None) -> Path:
    """Save a project to JSON. Returns the written file path."""
    target = Path(path) if path else (
        Path(project.file_path) if project.file_path else default_project_path(project)
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: Path) -> Project:
    """Load a project from a JSON file."""
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(source)
    return project


def list_project_files() -> List[Path]:
    """List JSON project files stored in src/data/projects/."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob("*.json"))
