"""Configuration management for the maze project."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"

DEFAULT_START_POINT: Tuple[int, int] = (0, 0)
DEFAULT_SIZE: int = 21
DEFAULT_ITERATIONS: int = 3
DEFAULT_ALGORITHMS: Tuple[str, ...] = ("dfs", "bfs", "astar")


@dataclass
class Config:
    """Project configuration values, optionally loaded from a JSON file."""

    default_start_point: Tuple[int, int] = DEFAULT_START_POINT
    default_size: int = DEFAULT_SIZE
    default_iterations: int = DEFAULT_ITERATIONS
    default_algorithms: List[str] = field(default_factory=lambda: list(DEFAULT_ALGORITHMS))
    config_file_path: str = ""

    def to_dict(self) -> Dict[str, object]:
        """Return the configuration as a JSON-serialisable dictionary."""
        return {
            "default_start_point": [int(self.default_start_point[0]),
                                    int(self.default_start_point[1])],
            "default_size": int(self.default_size),
            "default_iterations": int(self.default_iterations),
            "default_algorithms": list(self.default_algorithms),
        }

    def save(self, path: Optional[Union[str, Path]] = None) -> str:
        """Write the configuration to a JSON file and return its path."""
        target = Path(path) if path else (
            Path(self.config_file_path) if self.config_file_path else DEFAULT_CONFIG_PATH)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        self.config_file_path = str(target)
        return str(target)

    @classmethod
    def load(cls, path: Optional[Union[str, Path]] = None) -> "Config":
        """Load configuration from JSON; falls back to defaults if the file is missing."""
        target = Path(path) if path else DEFAULT_CONFIG_PATH
        if not target.is_file():
            return cls(config_file_path=str(target))
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"invalid configuration file {target}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"configuration file {target} must contain a JSON object")
        try:
            start = data.get("default_start_point", list(DEFAULT_START_POINT))
            start_point = (int(start[0]), int(start[1]))
            default_size = int(data.get("default_size", DEFAULT_SIZE))
            iterations = int(data.get("default_iterations", DEFAULT_ITERATIONS))
            algorithms = [str(a).lower() for a in
                          data.get("default_algorithms", list(DEFAULT_ALGORITHMS))]
        except (TypeError, ValueError, IndexError, KeyError) as exc:
            raise ValueError(f"invalid values in configuration file {target}: {exc}") from exc
        return cls(default_start_point=start_point,
                   default_size=default_size,
                   default_iterations=iterations,
                   default_algorithms=algorithms,
                   config_file_path=str(target))
