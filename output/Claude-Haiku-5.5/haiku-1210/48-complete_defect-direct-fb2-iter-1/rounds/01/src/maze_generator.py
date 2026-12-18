"""Maze generation facade and wall-removal post-processing."""

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

import config
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.grid_utils import snap_to_cell
from algorithms.prim_generator import generate_prim_maze
from algorithms.search_utils import count_components, farthest_cell, open_mask, to_point
from maze_validator import MazeValidator


class MazeGenerator:
    """Generates perfect mazes with DFS or PRIM and removes walls on request."""

    _GENERATORS = {
        "dfs": generate_dfs_maze,
        "prim": generate_prim_maze,
    }

    def __init__(self) -> None:
        self._validator = MazeValidator()

    def generate(self, algorithm: Any, size: Any, start_point: Any = None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or [rows, cols].
            start_point: [row, col] start coordinate, default [0, 0]. Odd
                coordinates are snapped down to the cell grid.
            seed: optional random seed for reproducible mazes.

        Returns:
            dict with success, error, algorithm, maze_matrix (uint8 ndarray or None),
            start_point, end_point (list[int] or None), generation_time, size.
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
            name = self._normalize_algorithm(algorithm)
            result["algorithm"] = name
            rows, cols = self._parse_size(size)
            result["size"] = [rows, cols]
            requested = self._parse_start(start_point, rows, cols)
            rng = random.Random(seed)

            began = time.perf_counter()
            maze = self._GENERATORS[name](rows, cols, requested, rng)
            elapsed = time.perf_counter() - began

            start_cell = snap_to_cell(requested)
            end_cell, _ = farthest_cell(open_mask(maze), start_cell)
            result.update({
                "success": True,
                "maze_matrix": maze,
                "start_point": list(start_cell),
                "end_point": list(end_cell),
                "generation_time": float(elapsed),
            })
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls and return the optimized maze.

        Only walls adjacent to at least one open cell are eligible, and the
        outer border is never opened. Connectivity is verified after removal.

        Raises:
            ValueError: for invalid matrices, negative counts, or too many walls requested.
            TypeError: if wall_count is not an integer.
            RuntimeError: if the post-removal verification fails.
        """
        report = self._validator.validate(maze_matrix)
        if not report["valid"]:
            raise ValueError("invalid maze matrix: " + report["error_message"])
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = np.asarray(maze_matrix).astype(np.uint8).copy()
        rows, cols = maze.shape
        open_grid = open_mask(maze)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == 1 and self._has_open_neighbor(open_grid, r, c):
                    candidates.append((r, c))
        if wall_count > len(candidates):
            raise ValueError(
                f"cannot remove {wall_count} walls: only {len(candidates)} eligible interior walls exist"
            )

        before_walls = int(np.count_nonzero(maze == 1))
        components_before = count_components(open_grid)
        rng = random.Random(seed)
        rng.shuffle(candidates)
        for r, c in candidates[:wall_count]:
            maze[r, c] = 0

        if count_components(open_mask(maze)) > components_before:
            raise RuntimeError("wall removal disconnected the maze; verification failed")
        removed = before_walls - int(np.count_nonzero(maze == 1))
        if removed != wall_count:
            raise RuntimeError(f"verification failed: expected to remove {wall_count} walls, removed {removed}")
        return maze

    @staticmethod
    def _has_open_neighbor(open_grid, r: int, c: int) -> bool:
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if open_grid[r + dr][c + dc]:
                return True
        return False

    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
        name = algorithm.strip().lower()
        if name not in MazeGenerator._GENERATORS:
            raise ValueError(f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'")
        return name

    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise TypeError("size must be an int or [rows, cols]")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        else:
            try:
                items = list(size)
            except TypeError as exc:
                raise TypeError("size must be an int or [rows, cols]") from exc
            if len(items) != 2:
                raise ValueError(f"size must have 2 components [rows, cols], got {len(items)}")
            for item in items:
                if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
                    raise TypeError("size components must be integers")
            rows, cols = int(items[0]), int(items[1])
        for value in (rows, cols):
            if value < config.MIN_MAZE_SIZE:
                raise ValueError(
                    f"maze dimensions must be at least {config.MIN_MAZE_SIZE}, got {value}"
                    + (" (negative sizes are not allowed)" if value < 0 else "")
                )
            if value > config.MAX_MAZE_SIZE:
                raise ValueError(f"maze dimensions must not exceed {config.MAX_MAZE_SIZE}, got {value}")
        return rows, cols

    @staticmethod
    def _parse_start(start_point: Any, rows: int, cols: int) -> Tuple[int, int]:
        if start_point is None:
            start_point = list(config.DEFAULT_START_POINT)
        point = to_point(start_point, "start_point")
        r, c = point
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(f"start_point {list(point)} is out of bounds for maze size {rows}x{cols}")
        return point
