"""Save, load and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import PROJECTS_DIR, Project


def safe_filename(name: str) -> str:
    """Make a project name safe to use as a file name."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return cleaned or "project"


def save_project(project: Project, path: Union[str, Path, None] = None) -> Path:
    """Save a project to JSON. Default location: src/data/projects/<name>.json."""
    target = Path(path) if path else PROJECTS_DIR / f"{safe_filename(project.name)}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name stored in src/data/projects/."""
    text = str(name_or_path)
    if text.lower().endswith(".json"):
        candidate = Path(text)
        if not candidate.is_absolute() and not candidate.exists():
            candidate = PROJECTS_DIR / candidate
    else:
        candidate = PROJECTS_DIR / f"{safe_filename(text)}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {candidate}")
    with candidate.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
