"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Write the project to <directory>/<name>.json and return the file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{project.name}.json"
    project.saved_at = datetime.now()
    project.file_path = str(path)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path, by project name, or by file name under PROJECTS_DIR."""
    text = str(name_or_path).strip()
    candidates = [Path(text), PROJECTS_DIR / f"{text}.json", PROJECTS_DIR / text]
    path = next((c for c in candidates if c.is_file()), None)
    if path is None:
        raise FileNotFoundError(f"project file not found: {text}")
    data = json.loads(path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(path)
    return project


def list_projects() -> List[Path]:
    """Return the JSON project files available in PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
