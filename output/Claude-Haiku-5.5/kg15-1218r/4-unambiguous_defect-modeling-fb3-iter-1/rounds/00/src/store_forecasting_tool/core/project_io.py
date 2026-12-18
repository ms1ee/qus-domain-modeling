"""Saving and loading project files in JSON format."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

# <package root>/src/data/projects
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("._")
    return stem or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save the project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    project.last_saved_at = datetime.now().isoformat(timespec="seconds")
    project.file_path = str(path)
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    data = json.loads(file_path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List saved project JSON files."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
