"""Domain model classes for mazes and their metadata."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a maze."""

    size: Tuple[int, ...]
    generation_algorithm: str = "unknown"
    created_at: str = field(
        default_factory=lambda: datetime.now().isoformat(timespec="seconds")
    )
    custom_fields: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Return a plain dictionary representation."""
        return {
            "size": list(self.size),
            "generation_algorithm": self.generation_algorithm,
            "created_at": self.created_at,
            "custom_fields": dict(self.custom_fields),
        }

    @classmethod
    def from_dict(
        cls, data: Dict[str, Any], default_size: Sequence[int] = (0, 0)
    ) -> "MazeMetadata":
        """Build metadata from a dictionary, moving unknown keys into custom_fields."""
        known = {"size", "generation_algorithm", "created_at", "custom_fields"}
        custom: Dict[str, Any] = dict(data.get("custom_fields") or {})
        for key, value in data.items():
            if key not in known:
                custom[key] = value
        size = tuple(int(x) for x in data.get("size", default_size))
        return cls(
            size=size,
            generation_algorithm=str(data.get("generation_algorithm", "unknown")),
            created_at=str(
                data.get("created_at")
                or datetime.now().isoformat(timespec="seconds")
            ),
            custom_fields=custom,
        )


@dataclass
class Maze:
    """A maze matrix together with its start and end coordinates."""

    maze_matrix: np.ndarray
    start_point: Optional[List[int]] = None
    end_point: Optional[List[int]] = None

    @property
    def rows(self) -> int:
        return int(self.maze_matrix.shape[0])

    @property
    def cols(self) -> int:
        return int(self.maze_matrix.shape[1])
