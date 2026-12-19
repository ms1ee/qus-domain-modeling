"""Maze generation facade: generation, wall removal and statistics."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import check_matrix, count_components, parse_point
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generate mazes and post-process them by removing walls.

    Size semantics: ``size`` is the number of cells per dimension (an int for
    a square maze or a ``(rows, cols)`` pair). The resulting maze matrix has
    shape ``(2*rows+1, 2*cols+1)`` with 1 = wall and 0 = path.
    """

    name = "MazeGenerator"
    SUPPORTED = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None, config: Any = None) -> None:
        self._rng = random.Random(seed)
        self._config = config
        self.last_removal_report: Dict[str, Any] = {}

    # ------------------------------------------------------------------ #
    # Generation
    # ------------------------------------------------------------------ #
    def generate(self, algorithm: str, size: Any, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per dimension (int or (rows, cols)).
            start_point: [row, col] in matrix coordinates; defaults to [0, 0].

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point ([row, col]), end_point ([row, col]), generation_time (s),
            size, connected.
        """
        algo_name = algorithm.strip().lower() if isinstance(algorithm, str) else str(algorithm)
        if algo_name not in self.SUPPORTED:
            return self._failure(algo_name, f"unsupported algorithm {algorithm!r}; choose from dfs, prim")

        rows, cols, error = self._parse_size(size)
        if error is not None:
            return self._failure(algo_name, error)

        if start_point is None:
            start_point = [0, 0]
        point, error = parse_point(start_point, "start point")
        if error is not None:
            return self._failure(algo_name, error)
        r, c = point
        if not (0 <= r <= 2 * rows and 0 <= c <= 2 * cols):
            return self._failure(
                algo_name,
                f"start point {[r, c]} is out of bounds for maze of size {2 * rows + 1}x{2 * cols + 1}",
            )

        start_cell = (min(r // 2, rows - 1), min(c // 2, cols - 1))
        end_cell = (rows - 1, cols - 1)
        if end_cell == start_cell and rows * cols > 1:
            end_cell = (0, 0)

        generator = DFSGenerator(self._rng) if algo_name == "dfs" else PrimGenerator(self._rng)
        try:
            t0 = time.perf_counter()
            maze, _state = generator.generate(rows, cols, start_cell)
            elapsed = time.perf_counter() - t0
        except Exception as exc:
            return self._failure(algo_name, f"maze generation failed: {exc}")

        grid = maze.tolist()
        connected = count_components(grid, maze.shape[0], maze.shape[1]) == 1
        return {
            "success": True,
            "error": None,
            "algorithm": algo_name,
            "maze_matrix": maze,
            "start_point": [2 * start_cell[0] + 1, 2 * start_cell[1] + 1],
            "end_point": [2 * end_cell[0] + 1, 2 * end_cell[1] + 1],
            "generation_time": elapsed,
            "size": [int(maze.shape[0]), int(maze.shape[1])],
            "connected": connected,
        }

    # ------------------------------------------------------------------ #
    # Post-processing
    # ------------------------------------------------------------------ #
    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls.

        Only walls lying between two cells that are open on opposite sides
        are candidates, so the maze structure stays intact. Connectivity is
        verified after removal.

        Raises:
            ValueError: for invalid matrices or wall_count values.
        """
        matrix, error = check_matrix(maze_matrix)
        if error is not None:
            raise ValueError(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = matrix.shape
        original_grid = matrix.tolist()
        components_before = count_components(original_grid, rows, cols)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if (r + c) % 2 != 1 or original_grid[r][c] != 1:
                    continue
                vertical = original_grid[r - 1][c] == 0 and original_grid[r + 1][c] == 0
                horizontal = original_grid[r][c - 1] == 0 and original_grid[r][c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))

        count = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, count)
        result = matrix.copy()
        for r, c in chosen:
            result[r, c] = 0

        removed_walls = int(np.count_nonzero(matrix == 1) - np.count_nonzero(result == 1))
        if removed_walls != count:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        components_after = count_components(result.tolist(), rows, cols)
        if components_after > components_before:
            raise RuntimeError("wall removal verification failed: connectivity was broken")

        self.last_removal_report = {
            "requested": int(wall_count),
            "removed": removed_walls,
            "connected": components_after <= 1,
        }
        return result

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int, Optional[str]]:
        if isinstance(size, bool):
            return 0, 0, "maze size must be an integer or a (rows, cols) pair"
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif isinstance(size, (tuple, list)) and len(size) == 2 and all(
            isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size
        ):
            rows, cols = int(size[0]), int(size[1])
        else:
            return 0, 0, f"maze size must be an integer or a (rows, cols) pair, got {size!r}"
        if rows < 1 or cols < 1:
            return 0, 0, f"maze size must be positive, got {size!r}"
        return rows, cols, None

    @staticmethod
    def _failure(algorithm: str, message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
            "connected": False,
        }
