"""Save and load project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project as JSON and return the written path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat(timespec="seconds")
    path = target_dir / f"{_safe_filename(project.name)}.json"
    if not project.created_at:
        project.created_at = now
    project.last_saved_at = now
    project.file_path = str(path)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path: Union[str, Path]) -> Project:
    """Load a project JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List project JSON files in the projects directory."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
