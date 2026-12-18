"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from ..config import PROJECTS_DIR
from .project_models import Project


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    project.touch()
    path = target_dir / f"{_safe_filename(project.name)}.json"
    project.file_path = str(path)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or a file name inside the projects directory."""
    candidate = Path(path)
    if not candidate.exists():
        in_store = PROJECTS_DIR / candidate
        if in_store.suffix != ".json":
            in_store = in_store.with_suffix(".json")
        candidate = in_store
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {path}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    data["file_path"] = str(candidate)
    return Project.from_dict(data)


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
