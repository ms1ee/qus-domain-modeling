"""JSON persistence for projects stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def sanitize_filename(name: str) -> str:
    """Make a safe file name from a project name."""
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Returns the path of the written file."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{sanitize_filename(project.name)}.json"
    project.last_modified_at = datetime.now()
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        base_dir = Path(directory) if directory else PROJECTS_DIR
        candidate = base_dir / f"{sanitize_filename(str(path_or_name))}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    return sorted(target_dir.glob("*.json"))
