"""JSON persistence of project files under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip()).strip("._")
    return cleaned or "project"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Without a path, it goes to PROJECTS_DIR/<name>.json."""
    if path is None:
        target = PROJECTS_DIR / f"{sanitize_filename(project.name)}.json"
    else:
        target = Path(path)
        if target.parent == Path("."):
            target = PROJECTS_DIR / target.name
        if not target.suffix:
            target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path, or from a project name under PROJECTS_DIR."""
    target = Path(path)
    if not target.exists():
        candidate = PROJECTS_DIR / (target.name if target.suffix else f"{target.name}.json")
        if candidate.exists():
            target = candidate
        else:
            raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(target.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(target)
    return project


def list_project_files() -> List[Path]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
