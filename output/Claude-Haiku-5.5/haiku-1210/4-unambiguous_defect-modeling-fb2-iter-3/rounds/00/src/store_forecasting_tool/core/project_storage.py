"""Create, load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir(directory: Optional[Path] = None) -> Path:
    """Create the projects directory if needed and return it."""
    target = Path(directory) if directory is not None else PROJECTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE).strip("_")
    return stem or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON. Returns the written file path."""
    target_dir = ensure_projects_dir(directory)
    project.touch()
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    project.file_path = str(path)
    return path


def load_project(path: Path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"project file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_projects(directory: Optional[Path] = None) -> List[Path]:
    """List project JSON files in the projects directory."""
    target_dir = ensure_projects_dir(directory)
    return sorted(target_dir.glob("*.json"))
