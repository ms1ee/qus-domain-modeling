"""JSON project file creation, loading and saving under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _slug(name: str) -> str:
    """Convert a project name into a safe file name stem."""
    slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", name).strip("_")
    return slug or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save the project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    project.touch()
    path = target_dir / f"{_slug(project.name)}.json"
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    project.file_path = str(path)
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    candidate = Path(path_or_name)
    if not candidate.suffix:
        candidate = PROJECTS_DIR / f"{_slug(str(path_or_name))}.json"
    if not candidate.exists() and not candidate.is_absolute():
        fallback = PROJECTS_DIR / candidate.name
        if fallback.exists():
            candidate = fallback
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {candidate}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List project JSON files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
