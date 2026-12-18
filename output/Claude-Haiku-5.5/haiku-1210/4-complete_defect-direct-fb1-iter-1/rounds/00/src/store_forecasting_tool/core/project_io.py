"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"

PathLike = Union[str, Path]


def _resolve_project_path(name_or_path: PathLike, directory: Optional[PathLike] = None) -> Path:
    text = str(name_or_path)
    if Path(text).is_file():
        return Path(text)
    base = Path(directory) if directory else PROJECTS_DIR
    filename = text if text.lower().endswith(".json") else f"{text}.json"
    return base / filename


def save_project(project: Project, directory: Optional[PathLike] = None) -> Path:
    """Write the project to <directory>/<project name>.json and return the path."""
    base = Path(directory) if directory else PROJECTS_DIR
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{project.name}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: PathLike, directory: Optional[PathLike] = None) -> Project:
    """Load a project by name (from the projects directory) or by file path."""
    path = _resolve_project_path(name_or_path, directory)
    if not path.is_file():
        raise FileNotFoundError(f"project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[PathLike] = None) -> List[str]:
    """Return the names of the saved projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.is_dir():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
