"""Saving and loading project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from .project_models import Project

# <task root>/src/store_forecasting_tool/core/project_io.py -> src/data/projects
PROJECTS_DIR: Path = Path(__file__).resolve().parents[2] / "data" / "projects"


def slugify(name: str) -> str:
    """Convert a store name into a safe file name fragment."""
    slug = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", name.strip()).strip("_")
    return slug or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save the project as JSON and return the written file path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / f"{slugify(project.name)}.json"
    with file_path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return file_path


def load_project(file_path: Path) -> Project:
    """Load a project from a JSON file."""
    path = Path(file_path)
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_files(directory: Optional[Path] = None) -> List[Path]:
    """List the JSON project files available in the projects directory."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(p for p in target_dir.glob("*.json") if p.is_file())
