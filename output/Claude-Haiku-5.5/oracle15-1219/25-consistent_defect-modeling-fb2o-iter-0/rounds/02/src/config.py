"""Project paths, directory setup and small file-I/O helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ProjectPaths:
    """Collects every input and output location used by the program.

    Output layout follows section 5.5 of the PRD (output/images, output/data,
    output/results, output/reports).
    """

    def __init__(self, root: Optional[Path] = None,
                 output_dir: Optional[Path] = None,
                 data_file: Optional[Path] = None) -> None:
        self.root = Path(root) if root else PROJECT_ROOT
        self.output = Path(output_dir) if output_dir else self.root / "output"
        self.data_file = (Path(data_file) if data_file
                          else self.root / "data" / "epidemic_data.xlsx")
        self.images = self.output / "images"
        self.frames = self.images / "spatial_spread_frames"
        self.data = self.output / "data"
        self.results = self.output / "results"
        self.reports = self.output / "reports"
        self.config_file = self.root / "config" / "model_parameters.json"
        self.raw_csv = self.data / "raw_epidemic_data.csv"

    def directories(self) -> List[Path]:
        """Directories that must exist before any output is written."""
        return [self.images, self.frames, self.data, self.results,
                self.reports, self.config_file.parent]


def ensure_directories(paths: ProjectPaths) -> None:
    """Create all output directories if they do not exist."""
    for directory in paths.directories():
        directory.mkdir(parents=True, exist_ok=True)


def save_json(path: Path, payload: Any) -> Path:
    """Write ``payload`` as indented, UTF-8 JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=str)
    return path


def load_json(path: Path) -> Any:
    """Read a JSON file and return the decoded object."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_lines(path: Path, lines: Iterable[str]) -> Path:
    """Write text lines to ``path`` (UTF-8, newline terminated)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
