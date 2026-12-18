"""Save and load project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project) -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str) -> Project:
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(name_or_path)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_saved_projects() -> List[str]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
