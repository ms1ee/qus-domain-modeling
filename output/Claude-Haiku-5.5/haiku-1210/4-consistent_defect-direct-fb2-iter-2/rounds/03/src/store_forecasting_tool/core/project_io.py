"""Load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"


def safe_name(name: str) -> str:
    """Convert a project name into a filesystem-safe stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{safe_name(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path],
                 directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(path_or_name)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(path_or_name), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """List saved project names (file stems)."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
