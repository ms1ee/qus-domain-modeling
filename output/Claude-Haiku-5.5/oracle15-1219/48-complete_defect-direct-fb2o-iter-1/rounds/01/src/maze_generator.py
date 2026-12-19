"""High-level maze generation and wall-removal API."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import cell_grid_shape, resolve_maze_size, resolve_start_cell
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PATH, SUPPORTED_GENERATORS, WALL
from maze_validator import coerce_maze, count_open_components


class MazeGenerator:
    """Generates perfect mazes and post-processes them by removing walls."""

    def __init__(self, seed: Optional[int] = None) -> None:
        """Create a generator.

        Args:
            seed: Optional default random seed for reproducible mazes.
        """
        self._seed = seed

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze dimension as an int (square) or (rows, cols). Even values
                are increased by one so the maze has walls on every border.
            start_point: Optional [row, column] start. Defaults to [0, 0]. Odd
                coordinates are snapped down to the nearest cell (even index).
            seed: Optional random seed overriding the instance seed.

        Returns:
            On success: success=True, maze_matrix (uint8 ndarray of 0/1),
            start_point, end_point, generation_time (seconds), algorithm,
            maze_shape, open_cells, error=None.
            On failure: success=False and a descriptive error message.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if name not in SUPPORTED_GENERATORS:
            return self._error(
                algorithm,
                f"unsupported generation algorithm {algorithm!r}; "
                f"expected one of {', '.join(SUPPORTED_GENERATORS)}",
            )
        try:
            height, width = resolve_maze_size(size)
            start_cell = resolve_start_cell(start_point, height, width)
        except (TypeError, ValueError) as exc:
            return self._error(name, str(exc))

        effective_seed = seed if seed is not None else self._seed
        rng = random.Random(effective_seed)

        began = time.perf_counter()
        try:
            if name == "dfs":
                maze = generate_dfs_maze(height, width, start_cell, rng)
            else:
                maze = generate_prim_maze(height, width, start_cell, rng)
        except (MemoryError, ValueError) as exc:
            return self._error(name, f"maze generation failed: {exc}")
        elapsed = time.perf_counter() - began

        end_point = [height - 1, width - 1]
        if end_point == start_cell:
            end_point = [0, 0]

        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": list(start_cell),
            "end_point": end_point,
            "generation_time": float(elapsed),
            "maze_shape": [height, width],
            "open_cells": int(np.count_nonzero(maze == PATH)),
            "error": None,
        }

    def remove_walls(
        self,
        maze_matrix: Any,
        wall_count: int,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Remove randomly chosen interior walls from a maze.

        Only interior walls adjacent to at least one open cell are candidates;
        the outer border is never opened. Removing walls cannot split open
        regions, so connectivity is verified by comparing region counts.

        Args:
            maze_matrix: Original maze matrix (0 = path, 1 = wall).
            wall_count: Number of walls to remove (non-negative).
            seed: Optional random seed.

        Returns:
            A new uint8 numpy.ndarray with exactly ``wall_count`` fewer walls.

        Raises:
            TypeError: If wall_count is not an integer or the matrix is malformed.
            ValueError: If wall_count is negative, or too large for the available walls.
            RuntimeError: If post-removal verification fails.
        """
        grid = coerce_maze(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        height, width = grid.shape
        walls_before = int(np.count_nonzero(grid == WALL))
        components_before = count_open_components(grid)

        candidates = []
        for r in range(1, height - 1):
            for c in range(1, width - 1):
                if grid[r, c] != WALL:
                    continue
                if any(grid[r + dr, c + dc] == PATH for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                    candidates.append((r, c))

        if wall_count > len(candidates):
            raise ValueError(
                f"cannot remove {wall_count} walls: only {len(candidates)} removable interior walls exist"
            )

        rng = random.Random(seed if seed is not None else self._seed)
        rng.shuffle(candidates)
        result = grid.copy()
        for r, c in candidates[:wall_count]:
            result[r, c] = PATH

        walls_after = int(np.count_nonzero(result == WALL))
        if walls_before - walls_after != wall_count:
            raise RuntimeError(
                f"wall removal verification failed: expected {wall_count} walls removed, "
                f"got {walls_before - walls_after}"
            )
        if count_open_components(result) > components_before:
            raise RuntimeError("wall removal verification failed: maze connectivity was broken")
        return result

    @staticmethod
    def _error(algorithm: Any, message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "maze_shape": None,
            "open_cells": 0,
            "error": message,
        }
