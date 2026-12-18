"""Maze generation facade supporting DFS and PRIM algorithms."""

import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import Config
from grid_utils import (
    OPEN_VALUE,
    WALL_VALUE,
    in_bounds,
    open_component_count,
    point_to_list,
    to_point,
    validate_maze_array,
)

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


class MazeGenerator:
    """Generate mazes and remove walls from existing mazes."""

    def __init__(self, seed=None):
        self._seed = seed
        self._rng = np.random.default_rng(seed)
        self.last_removed_count = 0

    @staticmethod
    def parse_size(size):
        """Parse ``size`` as an int or a (rows, cols) pair.

        Raises:
            TypeError: for unsupported types.
            ValueError: for non-positive or oversized dimensions.
        """
        if isinstance(size, (bool, np.bool_)):
            raise TypeError("maze size must be an integer or a (rows, cols) pair")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif isinstance(size, (list, tuple, np.ndarray)):
            rows, cols = to_point(size, "size")
        else:
            raise TypeError("maze size must be an integer or a (rows, cols) pair")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got {size!r}")
        if max(rows, cols) > Config.MAX_MAZE_DIMENSION:
            raise ValueError(
                f"maze dimension must not exceed {Config.MAX_MAZE_DIMENSION}, got {size!r}")
        return rows, cols

    @staticmethod
    def _resolve_start(start_point, rows, cols):
        """Validate the start point and snap it to the cell grid (even coordinates)."""
        if start_point is None:
            start_point = Config.DEFAULT_START_POINT
        point = to_point(start_point, "start_point")
        if not in_bounds((rows, cols), point):
            raise ValueError(
                f"start_point {list(point)} is out of bounds for maze of size {rows}x{cols}")
        return (point[0] - point[0] % 2, point[1] - point[1] % 2)

    @staticmethod
    def _failure(message, algorithm=None):
        return {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
            "error": message,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] starting point (default [0, 0]).
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys success, maze_matrix, start_point, end_point,
            generation_time, size, error.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if name not in GENERATORS:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {sorted(GENERATORS)}", algorithm)
        try:
            rows, cols = self.parse_size(size)
            start = self._resolve_start(start_point, rows, cols)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), name)

        rng = self._rng if seed is None else np.random.default_rng(seed)
        began = time.perf_counter()
        maze = GENERATORS[name](rows, cols, start, rng)
        elapsed = time.perf_counter() - began

        end = ((rows - 1) - (rows - 1) % 2, (cols - 1) - (cols - 1) % 2)
        if open_component_count(maze) != 1:
            return self._failure("internal error: generated maze is not fully connected", name)

        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": point_to_list(start),
            "end_point": point_to_list(end),
            "generation_time": float(elapsed),
            "size": [rows, cols],
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls while keeping the maze connected.

        Only walls with two opposite open neighbours are candidates, so the
        outer border stays intact. The number of removed walls is stored in
        ``self.last_removed_count``.

        Returns:
            numpy.ndarray (uint8) optimized maze matrix.

        Raises:
            TypeError: if wall_count is not an integer.
            ValueError: for invalid maze data or negative wall_count, or if
                the removal could not be verified.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        maze = validate_maze_array(maze_matrix).copy()
        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze == WALL_VALUE))

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != WALL_VALUE:
                    continue
                vertical = maze[r - 1, c] == OPEN_VALUE and maze[r + 1, c] == OPEN_VALUE
                horizontal = maze[r, c - 1] == OPEN_VALUE and maze[r, c + 1] == OPEN_VALUE
                if vertical or horizontal:
                    candidates.append((r, c))

        order = self._rng.permutation(len(candidates))
        components_before = open_component_count(maze)
        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = candidates[int(idx)]
            maze[r, c] = OPEN_VALUE
            if open_component_count(maze) > components_before:
                maze[r, c] = WALL_VALUE
                continue
            removed += 1

        walls_after = int(np.count_nonzero(maze == WALL_VALUE))
        if walls_before - walls_after != removed:
            raise ValueError("internal error: wall removal could not be verified")
        if open_component_count(maze) > components_before:
            raise ValueError("internal error: wall removal disconnected the maze")
        self.last_removed_count = removed
        return maze
