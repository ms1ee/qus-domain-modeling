"""Load and save project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from ..paths import PROJECTS_DIR
from .project_models import Project


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", name).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Write the project to ``<directory>/<name>.json`` and return the path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    project.touch()
    path = target_dir / f"{_safe_name(project.name)}.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    project.file_path = str(path)
    return path


def load_project(path: Path | str) -> Project:
    """Load a project from a JSON file."""
    path = Path(path)
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_project_files(directory: Optional[Path] = None) -> List[Path]:
    """List saved project JSON files."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
