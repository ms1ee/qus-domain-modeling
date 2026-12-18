"""High-level maze generation facade with optional wall removal."""

import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import count_components, ensure_maze_array
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import PATH_VALUE, SUPPORTED_GENERATORS, WALL_VALUE


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them."""

    def __init__(self) -> None:
        self._generators = {
            "dfs": DFSGenerator(),
            "prim": PrimGenerator(),
        }

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
        wall_count: int = 0,
    ) -> Dict[str, Any]:
        """Generate a maze with the chosen algorithm ("dfs" or "prim").

        Returns a dict with keys ``success``, ``error``, ``algorithm``,
        ``maze_matrix``, ``start_point``, ``end_point`` and
        ``generation_time``. Invalid input yields ``success=False`` and a
        descriptive ``error`` message instead of raising.
        """
        key = self._normalize_algorithm(algorithm)
        if key is None:
            return self._error(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {', '.join(SUPPORTED_GENERATORS)}"
            )
        try:
            raw = self._generators[key].generate(size, start_point, seed)
            matrix = raw["maze_matrix"]
            if wall_count:
                matrix = self.remove_walls(matrix, wall_count, seed)
        except ValueError as exc:
            return self._error(str(exc))
        except RuntimeError as exc:
            return self._error(f"generation failed: {exc}")

        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": matrix,
            "start_point": raw["start_point"],
            "end_point": raw["end_point"],
            "generation_time": raw["generation_time"],
            "statistics": {
                "generation_time_seconds": raw["generation_time"],
                "shape": list(matrix.shape),
                "open_cells": int(np.sum(matrix == PATH_VALUE)),
                "walls_removed_requested": int(wall_count),
            },
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Return a copy of the maze with up to *wall_count* walls removed.

        Only interior walls that lie between two adjacent path cells are
        candidates, so connectivity is preserved. The number of removed walls
        equals *wall_count* unless fewer candidates exist. Raises ValueError
        for invalid arguments.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be a non-negative integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must not be negative, got {wall_count}")
        arr = ensure_maze_array(maze_matrix)
        out = arr.copy()
        rows, cols = arr.shape
        if rows < 3 or cols < 3:
            return out

        inner = arr[1:-1, 1:-1] == WALL_VALUE
        horizontal = (arr[1:-1, :-2] == PATH_VALUE) & (arr[1:-1, 2:] == PATH_VALUE)
        vertical = (arr[:-2, 1:-1] == PATH_VALUE) & (arr[2:, 1:-1] == PATH_VALUE)
        mask = inner & (horizontal | vertical)
        rs, cs = np.nonzero(mask)
        candidates = list(zip((rs + 1).tolist(), (cs + 1).tolist()))

        before = count_components(arr)
        rng = random.Random(seed)
        k = min(int(wall_count), len(candidates))
        for r, c in rng.sample(candidates, k):
            out[r, c] = PATH_VALUE

        after = count_components(out)
        if after > before:
            raise RuntimeError("connectivity check failed after wall removal")
        return out

    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> Optional[str]:
        if not isinstance(algorithm, str):
            return None
        key = algorithm.strip().lower()
        return key if key in SUPPORTED_GENERATORS else None

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
        }
