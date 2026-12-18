"""Save, load and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", name).strip("_")
    return stem or "project"


def ensure_projects_dir() -> Path:
    """Create the projects directory when it does not exist and return it."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    ensure_projects_dir()
    if path is not None:
        target = Path(path)
    elif project.file_path:
        target = Path(project.file_path)
    else:
        target = PROJECTS_DIR / f"{_safe_file_stem(project.name)}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    project.updated_at = datetime.now()
    project.file_path = str(target)
    target.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
                      encoding="utf-8")
    return target


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file. Relative names are resolved under the projects directory."""
    candidate = Path(path)
    if not candidate.exists():
        alternative = PROJECTS_DIR / candidate.name
        if alternative.exists():
            candidate = alternative
        elif (PROJECTS_DIR / f"{candidate.name}.json").exists():
            candidate = PROJECTS_DIR / f"{candidate.name}.json"
        else:
            raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_project_files() -> List[Path]:
    """List JSON project files in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
