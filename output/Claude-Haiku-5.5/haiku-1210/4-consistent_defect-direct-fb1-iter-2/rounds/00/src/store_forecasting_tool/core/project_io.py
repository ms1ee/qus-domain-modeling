"""Saving and loading project files (JSON) under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .paths import PROJECTS_DIR
from .project_models import Project

PathLike = Union[str, Path]


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return stem or "project"


def project_file_path(name: str, directory: PathLike = PROJECTS_DIR) -> Path:
    return Path(directory) / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: PathLike = PROJECTS_DIR) -> Path:
    """Write the project to <directory>/<name>.json and return the path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name, directory)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: PathLike, directory: PathLike = PROJECTS_DIR) -> Project:
    """Load a project from a JSON file path, or from the projects directory by name."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        alt = Path(directory) / candidate.name
        if not alt.suffix:
            alt = alt.with_suffix(".json")
        candidate = alt
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_project_files(directory: PathLike = PROJECTS_DIR) -> List[Path]:
    directory = Path(directory)
    if not directory.exists():
        return []
    return sorted(directory.glob("*.json"))
