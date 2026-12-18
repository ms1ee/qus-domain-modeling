"""Maze generation facade: DFS and PRIM generation plus wall removal."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional, Sequence

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINTS
from maze_validator import count_path_components, find_removable_walls


class MazeGenerator:
    """Generates mazes and optionally removes walls for post-processing.

    Maze encoding: 0 = path, 1 = wall.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self.name = "MazeGenerator"
        self.size: Optional[tuple] = None
        self.start_point: Optional[list] = None
        self._rng = random.Random(seed)
        self._dfs = DFSGenerator(self._rng)
        self._prim = PrimGenerator(self._rng)

    def generate(
        self,
        algorithm: str,
        size,
        start_point: Optional[Sequence[int]] = None,
        wall_count: int = 0,
    ) -> Dict[str, Any]:
        """Generate a maze with the chosen algorithm ("dfs" or "prim").

        Returns:
            dict with keys success, error, algorithm, maze_matrix,
            start_point, end_point and generation_time.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if key not in self.SUPPORTED_ALGORITHMS:
            return self._failure(
                f"unsupported algorithm {algorithm!r}; choose from dfs, prim", key
            )

        started = time.perf_counter()
        try:
            if start_point is None:
                start_point = DEFAULT_START_POINTS[key]
            generator = self._dfs if key == "dfs" else self._prim
            result = generator.generate(size, start_point)
            maze = result["maze_matrix"]
            if wall_count:
                maze = self.remove_walls(maze, wall_count)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), key)

        elapsed = time.perf_counter() - started
        self.size = (int(maze.shape[0]), int(maze.shape[1]))
        self.start_point = list(result["start_point"])
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": maze,
            "start_point": list(result["start_point"]),
            "end_point": list(result["end_point"]),
            "generation_time": elapsed,
        }

    def remove_walls(self, maze_matrix, wall_count: int) -> np.ndarray:
        """Randomly remove up to ``wall_count`` walls lying between two path cells.

        A removable wall has path cells on both sides in one direction
        (left/right or up/down). Removing such walls never disconnects the
        maze; connectivity is verified anyway. Returns a new matrix; the input
        is not modified. The result has the same dtype as the input.

        Raises:
            TypeError / ValueError with a descriptive message for invalid input.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise TypeError(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        if maze_matrix.size == 0:
            raise ValueError("maze_matrix is empty")
        if maze_matrix.ndim != 2:
            raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        if not np.isin(maze_matrix, (0, 1)).all():
            raise ValueError("maze_matrix contains values other than 0 and 1")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        original_dtype = maze_matrix.dtype
        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        if wall_count == 0:
            return maze.astype(original_dtype)

        candidates = find_removable_walls(maze)
        if not candidates:
            return maze.astype(original_dtype)

        k = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, k)
        trial = maze.copy()
        for r, c in chosen:
            trial[r, c] = 0

        # Removing walls between path cells cannot split the open region;
        # verify it anyway and keep the original if connectivity got worse.
        if count_path_components(trial) <= count_path_components(maze):
            maze = trial
        return maze.astype(original_dtype)

    def _failure(self, message: str, algorithm: Optional[str]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
