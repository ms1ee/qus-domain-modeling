"""Create, load and save project files in JSON format."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import PROJECTS_DIR, Project

PathLike = Union[str, Path]


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return stem or "untitled"


def project_file_path(name: str) -> Path:
    """Default JSON location for a project called ``name``."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Optional[PathLike] = None) -> Path:
    """Save the project as JSON. Returns the written path."""
    if path is None:
        target = project_file_path(project.name)
    else:
        target = Path(path)
        if not target.is_absolute() and target.parent == Path("."):
            target = PROJECTS_DIR / target
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def load_project(path: PathLike) -> Project:
    """Load a project from a JSON file path or a project name stored in PROJECTS_DIR."""
    candidates = [Path(path), PROJECTS_DIR / str(path), PROJECTS_DIR / f"{path}.json"]
    for candidate in candidates:
        if candidate.is_file():
            with open(candidate, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project file not found: {path}")


def list_project_files() -> List[Path]:
    """All JSON project files under src/data/projects/."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
