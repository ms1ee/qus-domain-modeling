"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .paths import PROJECTS_DIR
from .project_models import Project


def safe_file_stem(name: str) -> str:
    """Convert a project name to a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem.strip("_") or "project"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Write the project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{safe_file_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project from a JSON file path or from a project name inside the projects folder."""
    base_dir = Path(directory) if directory else PROJECTS_DIR
    candidate = Path(path_or_name)
    if not candidate.is_file():
        text = str(path_or_name)
        file_name = text if text.lower().endswith(".json") else f"{safe_file_stem(text)}.json"
        candidate = base_dir / file_name
    if not candidate.is_file():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List the JSON project files available in the projects folder."""
    base_dir = Path(directory) if directory else PROJECTS_DIR
    if not base_dir.is_dir():
        return []
    return sorted(base_dir.glob("*.json"))
