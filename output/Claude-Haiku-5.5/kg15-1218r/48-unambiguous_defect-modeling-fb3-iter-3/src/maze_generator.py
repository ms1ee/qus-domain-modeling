"""High-level maze generation facade and wall-removal post-processing."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    NEIGHBOR_OFFSETS,
    coerce_maze_matrix,
    count_open_regions,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them.

    ``size`` is the number of cells per side; the returned matrix has shape
    ``(2*size+1, 2*size+1)`` with ``0`` for paths and ``1`` for walls.
    """

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, seed: Optional[int] = None, settings: Optional[Dict[str, Any]] = None):
        self.seed = seed
        self.settings = dict(settings) if settings else {}
        self.algorithm_name = None
        self.last_removed_count = 0

    def generate(self, algorithm: str, size: Any, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys: success, error, algorithm, maze_matrix,
        start_point, end_point, generation_time. Errors never raise.
        """
        key = str(algorithm).lower().strip() if algorithm is not None else ""
        if key not in self.ALGORITHMS:
            return self._failure(key, f"unsupported generation algorithm {algorithm!r}; "
                                      "choose from 'dfs' or 'prim'")
        if start_point is None:
            start_point = self.settings.get("default_start_point", [0, 0])
        use_seed = seed if seed is not None else self.seed
        try:
            generator = self.ALGORITHMS[key]()
            result = generator.generate(size, start_point=start_point, seed=use_seed)
        except ValueError as exc:
            return self._failure(key, str(exc))
        except Exception as exc:  # keep the program running on unexpected errors
            return self._failure(key, f"unexpected generation error: {exc}")
        self.algorithm_name = key
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": result.maze_matrix,
            "start_point": result.start_point,
            "end_point": result.end_point,
            "generation_time": result.generation_time,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int,
                     seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls.

        Only interior walls adjacent to at least two open cells are candidates,
        so the outer border is kept. If fewer candidates exist than requested,
        all candidates are removed; ``self.last_removed_count`` records the actual
        number. Connectivity is verified after removal.

        Raises:
            ValueError: for invalid matrices or wall_count.
            RuntimeError: if verification of the result fails.
        """
        maze = coerce_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        regions_before = count_open_regions(maze)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL_VALUE:
                    open_neighbors = sum(
                        1 for dr, dc in NEIGHBOR_OFFSETS if maze[r + dr, c + dc] == PATH_VALUE
                    )
                    if open_neighbors >= 2:
                        candidates.append((r, c))

        rng = np.random.default_rng(seed if seed is not None else self.seed)
        k = min(int(wall_count), len(candidates))
        result = maze.copy()
        if k > 0:
            picks = rng.choice(len(candidates), size=k, replace=False)
            for idx in picks:
                r, c = candidates[int(idx)]
                result[r, c] = PATH_VALUE

        removed = int(np.count_nonzero(maze != result))
        if removed != k:
            raise RuntimeError(f"wall removal verification failed: expected {k}, removed {removed}")
        if count_open_regions(result) > regions_before:
            raise RuntimeError("wall removal broke maze connectivity")
        self.last_removed_count = removed
        return result

    @staticmethod
    def _failure(key: str, message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": key,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
