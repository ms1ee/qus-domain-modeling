"""Save, load and list project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .constants import PROJECTS_DIR
from .project_models import Project


def safe_filename(name: str) -> str:
    """Convert a project name into a filesystem-safe base name."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "project"


def project_file(name: str) -> Path:
    """Return the default JSON path for a project name."""
    return PROJECTS_DIR / f"{safe_filename(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Write a project to JSON. Returns the written path."""
    target = Path(path) if path else project_file(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name (stored under PROJECTS_DIR)."""
    candidate = Path(str(name_or_path))
    if candidate.is_file():
        path = candidate
    else:
        path = project_file(str(name_or_path))
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
