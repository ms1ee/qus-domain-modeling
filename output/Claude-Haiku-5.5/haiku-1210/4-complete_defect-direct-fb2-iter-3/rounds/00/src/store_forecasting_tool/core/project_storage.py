"""Loading and saving project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from ..core.project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _slugify(name: str) -> str:
    slug = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return slug or "project"


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{_slugify(name)}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name."""
    candidates = [Path(name_or_path), project_file_path(str(name_or_path))]
    for candidate in candidates:
        if candidate.is_file():
            with candidate.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project not found: {name_or_path}")


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.is_dir():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
