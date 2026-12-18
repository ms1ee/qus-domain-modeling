"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "src" / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE)
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project to ``<directory>/<name>.json`` and return the path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON path or from a project name in PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if not candidate.is_file():
        name = str(path_or_name)
        candidate = PROJECTS_DIR / (name if name.endswith(".json") else f"{name}.json")
    if not candidate.is_file():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with open(candidate, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names of stored project files (without extension)."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.is_dir():
        return []
    return sorted(p.stem for p in target_dir.glob("*.json"))
