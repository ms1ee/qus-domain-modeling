"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Union

from .project_models import Project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def _safe_stem(name: str) -> str:
    cleaned = "".join(c if (c.isalnum() or c in "-_") else "_" for c in name.strip())
    return cleaned or "project"


def project_path(name: str) -> Path:
    """Default JSON file path for a project name."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Union[str, Path, None] = None) -> Path:
    """Save a project to JSON and return the written path."""
    target = Path(path) if path else project_path(project.name)
    if not target.is_absolute():
        target = PROJECTS_DIR / target
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a path, a file name inside the projects folder, or a project name."""
    raw = Path(name_or_path)
    candidates = [raw, PROJECTS_DIR / raw, project_path(str(name_or_path))]
    if raw.suffix == "":
        candidates.append(PROJECTS_DIR / f"{raw}.json")
    for candidate in candidates:
        if candidate.is_file():
            with open(candidate, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return Project.from_dict(data)
    raise FileNotFoundError(f"project not found: {name_or_path}")


def list_projects() -> List[str]:
    """Return the names of saved project files (without extension)."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
