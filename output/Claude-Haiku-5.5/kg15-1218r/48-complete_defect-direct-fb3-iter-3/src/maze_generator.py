"""High-level maze generation and wall-removal API."""

import random
import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    count_components,
    is_int_value,
    normalize_maze_shape,
    snap_to_cell,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PATH, WALL
from maze_validator import MazeValidator

GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}


class MazeGenerator:
    """Generates perfect mazes and optionally removes walls to create loops."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self._validator = MazeValidator()
        self.last_generation_stats = {}
        self.last_removal_report = {}

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); even values are rounded up to odd.
            start_point: [row, col] start coordinate (default [0, 0]); snapped to
                the nearest open cell position.

        Returns:
            dict with keys maze_matrix (uint8 ndarray), start_point, end_point,
            generation_time, algorithm, shape, wall_count, valid.

        Raises:
            ValueError with a descriptive message for invalid input.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in GENERATORS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; choose from {sorted(GENERATORS)}"
            )
        name = algorithm.lower()
        shape = normalize_maze_shape(size)
        if start_point is None:
            start_point = [0, 0]
        start = snap_to_cell(start_point, shape)
        end = (shape[0] - 2, shape[1] - 2)

        began = time.perf_counter()
        maze = GENERATORS[name](shape, start, self._rng)
        elapsed = time.perf_counter() - began

        valid = self._validator.validate(maze, list(start), list(end))["valid"]
        stats = {
            "algorithm": name,
            "generation_time": elapsed,
            "shape": [shape[0], shape[1]],
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "open_count": int(np.count_nonzero(maze == PATH)),
            "valid": valid,
        }
        self.last_generation_stats = stats
        return {
            "maze_matrix": maze,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": elapsed,
            "algorithm": name,
            "shape": [shape[0], shape[1]],
            "wall_count": stats["wall_count"],
            "valid": valid,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is removed only if it touches at least one open cell, which means
        it cannot isolate a region. After removal the component count is verified.

        Returns:
            numpy.ndarray (uint8) with up to wall_count walls removed.
            The actual number removed is stored in last_removal_report.

        Raises:
            ValueError for an invalid wall_count or maze matrix.
        """
        if not is_int_value(wall_count) or wall_count < 0:
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")
        validation = self._validator.validate_format(maze_matrix)
        if not validation["valid"]:
            raise ValueError(f"invalid maze matrix: {validation['message']}")

        maze = np.asarray(maze_matrix, dtype=np.uint8).copy()
        rows, cols = maze.shape
        original_walls = int(np.count_nonzero(maze == WALL))
        base_components = count_components(maze)

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == WALL
        ]
        self._rng.shuffle(candidates)

        removed = []
        for row, col in candidates:
            if len(removed) >= wall_count:
                break
            touches_open = any(maze[row + d_r, col + d_c] == PATH for d_r, d_c in DIRECTIONS)
            if not touches_open:
                continue
            maze[row, col] = PATH
            removed.append((row, col))

        if count_components(maze) > base_components:
            raise RuntimeError("wall removal broke maze connectivity")
        remaining_walls = int(np.count_nonzero(maze == WALL))
        if remaining_walls != original_walls - len(removed):
            raise RuntimeError("wall removal verification failed")

        self.last_removal_report = {
            "requested": wall_count,
            "removed": len(removed),
            "walls_before": original_walls,
            "walls_after": remaining_walls,
            "warning": None if len(removed) == wall_count
            else f"only {len(removed)} of {wall_count} walls could be removed",
        }
        return maze
