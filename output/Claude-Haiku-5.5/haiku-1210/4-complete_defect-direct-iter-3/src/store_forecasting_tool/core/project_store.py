"""Load and save project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_file_stem(name: str) -> str:
    stem = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in name)
    return stem or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project to <directory>/<name>.json (default: src/data/projects/)."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name in src/data/projects/."""
    candidate = Path(str(name_or_path))
    if candidate.is_file():
        path = candidate
    else:
        file_name = candidate.name if candidate.suffix.lower() == ".json" else f"{candidate.name}.json"
        path = PROJECTS_DIR / file_name
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of stored projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
