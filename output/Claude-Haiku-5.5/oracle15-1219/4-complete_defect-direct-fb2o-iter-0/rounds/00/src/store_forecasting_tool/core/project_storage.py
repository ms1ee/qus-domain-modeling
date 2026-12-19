"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

# src/store_forecasting_tool/core/project_storage.py -> src/
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned or "project"


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{_safe_filename(name)}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project to JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Path] = None) -> Project:
    """Load a project either from an explicit JSON path or by project name."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
