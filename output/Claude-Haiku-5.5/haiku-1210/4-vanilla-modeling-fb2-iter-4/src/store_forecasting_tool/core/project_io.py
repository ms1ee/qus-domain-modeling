"""Create, load, save and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project

PathLike = Union[str, Path]


def ensure_projects_dir() -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return cleaned or "project"


def default_project_path(name: str) -> Path:
    return ensure_projects_dir() / f"{sanitize_filename(name)}.json"


def save_project(project: Project, path: Optional[PathLike] = None) -> Path:
    """Save the project as JSON. Without a path, uses the project's known file or
    ``src/data/projects/<name>.json``. Returns the written path."""
    if path is None:
        target = Path(project.file_path) if project.file_path else default_project_path(project.name)
    else:
        target = Path(path)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
        if not target.is_absolute() and target.parent == Path("."):
            target = ensure_projects_dir() / target.name
    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now()
    project.file_path = str(target)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def resolve_project_path(name_or_path: PathLike) -> Path:
    candidate = Path(name_or_path)
    if candidate.exists():
        return candidate
    options = [
        PROJECTS_DIR / candidate.name,
        PROJECTS_DIR / f"{candidate.name}.json",
        PROJECTS_DIR / f"{sanitize_filename(str(name_or_path))}.json",
    ]
    for option in options:
        if option.exists():
            return option
    raise FileNotFoundError(f"Project file not found: {name_or_path}")


def load_project(name_or_path: PathLike) -> Project:
    path = resolve_project_path(name_or_path)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_project_files() -> List[Path]:
    ensure_projects_dir()
    return sorted(PROJECTS_DIR.glob("*.json"))
