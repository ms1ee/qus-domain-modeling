"""JSON project file storage and CSV template locations."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = _DATA_DIR / "projects"
TEMPLATE_PATH = _DATA_DIR / "template.csv"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name).strip())
    return stem or "project"


def save_project(project: Project, directory: Path | str = PROJECTS_DIR) -> Path:
    """Save a project as JSON under the projects directory and return the file path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{_safe_stem(project.name)}.json"
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path: Path | str) -> Project:
    """Load a project from a JSON file."""
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Project file {path} does not contain a JSON object.")
    return Project.from_dict(data)


def list_project_files(directory: Path | str = PROJECTS_DIR) -> list[Path]:
    """List saved project JSON files (sorted by name)."""
    directory = Path(directory)
    if not directory.exists():
        return []
    return sorted(directory.glob("*.json"))
