"""Saving and loading project files in JSON format."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, fields
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .project_models import ForecastModel, Project

# <task root>/src/data/projects
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def safe_filename(name: str) -> str:
    """Make a project name safe to use as a file name."""
    cleaned = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name)).strip("_")
    return cleaned or "project"


def project_to_dict(project: Project) -> dict:
    """Convert a project to a JSON-serialisable dictionary."""
    return asdict(project)


def project_from_dict(data: dict) -> Project:
    """Build a project from a dictionary, ignoring unknown keys."""
    project_fields = {f.name for f in fields(Project)}
    values = {key: value for key, value in data.items() if key in project_fields}
    forecast_data = values.pop("forecast_model", None) or {}
    forecast_fields = {f.name for f in fields(ForecastModel)}
    values["forecast_model"] = ForecastModel(
        **{k: v for k, v in forecast_data.items() if k in forecast_fields}
    )
    return Project(**values)


def save_project(project: Project, path: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    now = datetime.now().isoformat(timespec="seconds")
    if not project.created_at:
        project.created_at = now
    project.updated_at = now
    if path is None:
        path = PROJECTS_DIR / f"{safe_filename(project.name)}.json"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project_to_dict(project), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path) -> Project:
    """Load a project from a JSON file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    try:
        project = project_from_dict(data)
    except TypeError as exc:
        raise ValueError(f"project file {path} is missing fields: {exc}") from exc
    project.file_path = str(path)
    return project


def list_project_files() -> List[Path]:
    """List the JSON project files stored under the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
