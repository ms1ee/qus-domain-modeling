"""Load, save and list project files stored as JSON."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem.strip("_") or "project"


def project_file_path(name: str) -> Path:
    """Return the default JSON path for a project name."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Union[str, Path, None] = None) -> Path:
    """Save a project as JSON. Returns the written file path."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by stored name or by explicit JSON file path."""
    text = str(name_or_path)
    candidate = Path(text)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        target = candidate
    else:
        target = project_file_path(text)
    if not target.exists():
        raise FileNotFoundError(f"Project file not found: {target}")
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """List the names of stored projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
