"""Configuration defaults for the maze system."""

from typing import Any, Dict, List, Optional, Tuple


class Config:
    """Central place for default parameters used across the project."""

    default_size: int = 21
    default_start_point: List[int] = [1, 1]
    default_iterations: int = 5
    default_algorithms: Tuple[str, ...] = ("dfs", "bfs", "astar")
    default_start_points: Dict[str, List[int]] = {"dfs": [0, 0], "prim": [1, 1]}
    random_seed: Optional[int] = None

    @classmethod
    def to_dict(cls) -> Dict[str, Any]:
        """Return the configuration as a plain dictionary."""
        return {
            "default_size": cls.default_size,
            "default_start_point": list(cls.default_start_point),
            "default_iterations": cls.default_iterations,
            "default_algorithms": list(cls.default_algorithms),
            "default_start_points": {k: list(v) for k, v in cls.default_start_points.items()},
            "random_seed": cls.random_seed,
        }
