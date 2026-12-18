"""Maze generation and post-processing (wall removal)."""
from __future__ import annotations

import random
import time
from typing import Any, Callable, Dict, List, Optional

import numpy as np

import config
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from utils.grid import (
    OPEN,
    WALL,
    analyze_matrix,
    count_components,
    last_cell_index,
    parse_point,
    snap_to_cell,
)

GeneratorFunc = Callable[[int, int, Any, random.Random], np.ndarray]

GENERATORS: Dict[str, GeneratorFunc] = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


class MazeGenerator:
    """Generates mazes with DFS or Prim's algorithm and removes walls."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.last_removed_walls: List[List[int]] = []

    @staticmethod
    def _parse_size(size: Any) -> tuple:
        """Parse an int or [rows, cols] size into a validated (rows, cols) tuple."""
        if isinstance(size, (list, tuple, np.ndarray)):
            values = list(size.tolist() if isinstance(size, np.ndarray) else size)
            if len(values) != 2:
                raise ValueError(f"size must be an int or [rows, cols], got {len(values)} values")
        elif isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise TypeError(f"size must be an integer or [rows, cols], got {size!r}")
        else:
            values = [size, size]
        dims: List[int] = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"maze size values must be integers, got {value!r}")
            if int(value) < config.MIN_MAZE_SIZE:
                raise ValueError(
                    f"maze size must be at least {config.MIN_MAZE_SIZE}; got {int(value)}"
                    + (" (negative size is not allowed)" if int(value) < 0 else "")
                )
            dims.append(int(value))
        return dims[0], dims[1]

    def generate(
        self,
        algorithm: Any,
        size: Any,
        start_point: Any = (0, 0),
    ) -> Dict[str, Any]:
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze dimension as an int (square) or [rows, cols].
            start_point: [row, column] starting coordinate (default [0, 0]).
                It is snapped to the enclosing passage cell if needed.

        Returns:
            Dictionary with success (bool), error (str or None), algorithm,
            maze_matrix (uint8 ndarray or None), start_point ([row, col] or None),
            end_point ([row, col] or None), generation_time (float seconds), size.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
        try:
            name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; choose from dfs, prim"
                )
            rows, cols = self._parse_size(size)
            start = parse_point(start_point, "start_point")
            if not (0 <= start[0] < rows and 0 <= start[1] < cols):
                raise ValueError(
                    f"start_point {list(start)} is out of bounds for maze of size {rows}x{cols}"
                )
            snapped = snap_to_cell(start)
            end = (last_cell_index(rows), last_cell_index(cols))
            if end == snapped:
                end = (0, 0)

            t0 = time.perf_counter()
            maze = GENERATORS[name](rows, cols, snapped, self._rng)
            elapsed = time.perf_counter() - t0

            result.update(
                success=True,
                algorithm=name,
                maze_matrix=maze.astype(np.uint8),
                start_point=[snapped[0], snapped[1]],
                end_point=[end[0], end[1]],
                generation_time=float(elapsed),
                size=[rows, cols],
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: Any) -> np.ndarray:
        """Randomly remove interior walls while keeping the maze connected.

        A candidate wall is opened only if the number of connected open regions
        does not increase, so a connected maze stays connected. The removed
        wall coordinates are stored in ``self.last_removed_walls``.

        Args:
            maze_matrix: Original maze matrix (0 open, 1 wall).
            wall_count: Number of walls to attempt to remove (non-negative int).

        Returns:
            Optimized maze matrix as a uint8 numpy array.

        Raises:
            TypeError: If wall_count is not an integer or the matrix is non-numeric.
            ValueError: If wall_count is negative or the matrix is invalid.
        """
        maze = analyze_matrix(maze_matrix).copy()
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}")
        if int(wall_count) < 0:
            raise ValueError(f"wall_count must be non-negative, got {int(wall_count)}")
        wall_count = int(wall_count)

        rows, cols = maze.shape
        grid = maze.tolist()
        components = count_components(grid)
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if grid[r][c] == WALL
        ]
        self._rng.shuffle(candidates)

        removed: List[List[int]] = []
        for r, c in candidates:
            if len(removed) >= wall_count:
                break
            grid[r][c] = OPEN
            if count_components(grid) <= components:
                removed.append([r, c])
            else:
                grid[r][c] = WALL
        self.last_removed_walls = removed
        return np.array(grid, dtype=np.uint8)
