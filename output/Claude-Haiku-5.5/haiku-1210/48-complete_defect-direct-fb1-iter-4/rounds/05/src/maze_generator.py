"""Maze generation (DFS and Prim) plus wall removal."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional

import numpy as np

import config
from algorithms.common import (
    bfs_distances,
    count_components,
    normalize_point,
    normalize_size,
    open_grid,
    snap_to_cell,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from maze_validator import MazeValidator


def _coerce_wall_count(wall_count: Any) -> int:
    """Convert wall_count to a non-negative int, accepting integral floats.

    Raises ValueError with a descriptive message for invalid values.
    """
    if isinstance(wall_count, (bool, np.bool_)):
        raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
    if isinstance(wall_count, (int, np.integer)):
        value = int(wall_count)
    elif isinstance(wall_count, (float, np.floating)) and float(wall_count).is_integer():
        value = int(wall_count)
    else:
        raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
    if value < 0:
        raise ValueError(f"wall_count must be non-negative, got {value}")
    return value


class MazeGenerator:
    """Generates perfect mazes and can randomly open walls in existing mazes."""

    ALGORITHMS = config.SUPPORTED_GENERATORS

    def __init__(self, seed: Optional[int] = config.DEFAULT_RANDOM_SEED):
        self._rng = random.Random(seed)
        self._validator = MazeValidator()
        self.last_wall_removal: Optional[Dict[str, Any]] = None

    def generate(self, algorithm: str, size: Any, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); must be positive.
            start_point: [row, col] generation start (default [0, 0]). Odd
                coordinates are snapped down to the nearest cell position.

        Returns a dict with keys:
            success (bool), algorithm, size ([rows, cols]), maze_matrix
            (numpy uint8, 0 = open, 1 = wall), start_point, end_point (the
            open cell farthest from start), generation_time (seconds), error.
        Errors are reported through the "error" key instead of raising.
        """
        result: Dict[str, Any] = {
            "success": False,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str):
                raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
            name = algorithm.strip().lower()
            if name not in self.ALGORITHMS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; "
                    f"expected one of {list(self.ALGORITHMS)}"
                )
            rows, cols = normalize_size(size)
            raw_start = [0, 0] if start_point is None else normalize_point(start_point, "start_point")
            if not (0 <= raw_start[0] < rows and 0 <= raw_start[1] < cols):
                raise ValueError(
                    f"start_point {raw_start} is out of bounds for maze of size ({rows}, {cols})"
                )
            start = snap_to_cell(raw_start, rows, cols)

            t0 = time.perf_counter()
            if name == "dfs":
                maze = generate_dfs_maze(rows, cols, start, self._rng)
            else:
                maze = generate_prim_maze(rows, cols, start, self._rng)
            elapsed = time.perf_counter() - t0

            grid = open_grid(maze)
            dist = bfs_distances(grid, rows, cols, start)
            end = list(start)
            best = 0
            for r in range(rows):
                for c in range(cols):
                    if dist[r][c] > best:
                        best = dist[r][c]
                        end = [r, c]

            result.update({
                "success": True,
                "algorithm": name,
                "size": [rows, cols],
                "maze_matrix": maze,
                "start_point": start,
                "end_point": end,
                "generation_time": float(elapsed),
            })
        except ValueError as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly open up to wall_count interior walls and return the new maze.

        A wall is opened only if it touches at least one open cell, which keeps
        every existing open region connected to the rest. After removal the
        number of connected regions is verified to be no larger than before;
        otherwise the original maze is returned unchanged.

        An invalid wall_count does not raise: the maze is returned unchanged
        and the reason is stored in self.last_wall_removal["error"].
        An invalid maze matrix raises ValueError with a descriptive message.
        Statistics are stored in self.last_wall_removal.
        """
        report = self._validator.validate(maze_matrix)
        if not report["valid"]:
            raise ValueError(f"invalid maze matrix: {report['error_message']}")

        original = np.array(maze_matrix, dtype=np.uint8)

        try:
            wall_count = _coerce_wall_count(wall_count)
        except ValueError as exc:
            self.last_wall_removal = {
                "requested": None,
                "removed": 0,
                "walls_before": int(np.count_nonzero(original == 1)),
                "walls_after": int(np.count_nonzero(original == 1)),
                "regions_before": None,
                "regions_after": None,
                "connectivity_preserved": True,
                "error": str(exc),
            }
            return original

        arr = original.copy()
        rows, cols = arr.shape
        walls_before = int(np.count_nonzero(arr == 1))
        components_before = count_components(open_grid(arr), rows, cols)

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if arr[r, c] == 1
        ]
        self._rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            has_open_neighbor = any(
                0 <= nr < rows and 0 <= nc < cols and arr[nr, nc] == 0
                for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
            )
            if has_open_neighbor:
                arr[r, c] = 0
                removed += 1

        components_after = count_components(open_grid(arr), rows, cols)
        if components_after > components_before:
            arr = original.copy()
            removed = 0
            components_after = components_before

        walls_after = int(np.count_nonzero(arr == 1))
        if walls_after != walls_before - removed:
            raise RuntimeError("wall removal bookkeeping mismatch")

        self.last_wall_removal = {
            "requested": int(wall_count),
            "removed": removed,
            "walls_before": walls_before,
            "walls_after": walls_after,
            "regions_before": components_before,
            "regions_after": components_after,
            "connectivity_preserved": components_after <= components_before,
            "error": None,
        }
        return arr
