"""Create, load, save and list project JSON files under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..config import PROJECTS_DIR
from .project_models import Project


def sanitize_file_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    return PROJECTS_DIR / f"{sanitize_file_stem(name)}.json"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Write the project to JSON. Returns the written file path."""
    target = Path(path) if path else project_file_path(project.name)
    project.touch()
    target.parent.mkdir(parents=True, exist_ok=True)
    project.file_path = str(target)
    target.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def create_project(project: Project, overwrite: bool = False) -> Path:
    """Create a new project file. Refuses to overwrite unless overwrite=True."""
    target = project_file_path(project.name)
    if target.exists() and not overwrite:
        raise FileExistsError(f"project file already exists: {target}")
    return save_project(project, target)


def load_project(name_or_path: str | Path) -> Project:
    candidate = Path(str(name_or_path))
    if candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"project not found: {name_or_path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_projects() -> list[str]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
