"""Maze generation facade with post-processing (wall removal)."""

import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import (
    NEIGHBOR_OFFSETS,
    bfs_distances,
    count_components,
    snap_to_cell,
    validate_maze_array,
    check_in_bounds,
    normalize_point,
)
from config import (
    DEFAULT_START_POINT,
    GENERATOR_ALGORITHMS,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
)


def _parse_size(size):
    """Parse size as an int (square) or [height, width] pair. Returns (height, width)."""
    if isinstance(size, np.ndarray):
        size = size.tolist()

    def _as_int(value):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError("maze size must be an integer or a pair of integers")
        return int(value)

    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("maze size pair must contain exactly two values [height, width]")
        height, width = _as_int(size[0]), _as_int(size[1])
    else:
        height = width = _as_int(size)

    for value in (height, width):
        if value < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be positive, got {value}")
        if value > MAX_MAZE_SIZE:
            raise ValueError(f"maze size {value} exceeds the maximum of {MAX_MAZE_SIZE}")
    return height, width


def _passable_neighbours(maze, row, col):
    height, width = maze.shape
    count = 0
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and maze[n_row, n_col] == 0:
            count += 1
    return count


class MazeGenerator:
    """Generates mazes with DFS or Prim's algorithm and removes walls."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or [height, width] matrix dimensions.
            start_point: [row, col] start coordinate (default [0, 0]). Snapped down to the
                nearest logical cell (even coordinates).

        Returns:
            dict with keys: success, maze_matrix (uint8 ndarray), start_point, end_point,
            generation_time (seconds), algorithm, size, error.
        """
        name = str(algorithm).strip().lower()
        try:
            if name not in GENERATOR_ALGORITHMS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; "
                    f"choose from {', '.join(GENERATOR_ALGORITHMS)}"
                )
            height, width = _parse_size(size)
            raw_start = DEFAULT_START_POINT if start_point is None else start_point
            start = normalize_point(raw_start, "start_point")
            check_in_bounds(start, (height, width), "start_point")
            snapped = snap_to_cell(start)

            t0 = time.perf_counter()
            if name == "dfs":
                maze, _state = dfs_generator.generate(height, width, snapped, self._rng)
            else:
                maze, _state = prim_generator.generate(height, width, snapped, self._rng)
            elapsed = time.perf_counter() - t0

            maze = np.asarray(maze, dtype=np.uint8)
            _dist, order = bfs_distances(maze == 0, snapped)
            end = order[-1]
            return {
                "success": True,
                "error": None,
                "maze_matrix": maze,
                "start_point": [int(snapped[0]), int(snapped[1])],
                "end_point": [int(end[0]), int(end[1])],
                "generation_time": float(elapsed),
                "algorithm": name,
                "size": [height, width],
            }
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": name,
                "size": None,
            }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open up to wall_count interior walls while preserving connectivity.

        A wall is only opened if at least one of its neighbours is passable, which
        guarantees the number of connected passable regions never increases. The
        result is verified before being returned; the outer boundary is never opened.

        Returns:
            uint8 ndarray with the optimised maze. self.last_removed_count holds the
            number of walls actually removed.

        Raises:
            ValueError for invalid maze or wall_count.
        """
        validate_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = np.array(maze_matrix, dtype=np.uint8, copy=True)
        height, width = result.shape
        initial_walls = int(np.count_nonzero(result == 1))
        initial_components = count_components(result == 0)

        strong, weak = [], []
        for row, col in np.argwhere(result == 1):
            row, col = int(row), int(col)
            if row == 0 or col == 0 or row == height - 1 or col == width - 1:
                continue
            neighbours = _passable_neighbours(result, row, col)
            if neighbours >= 2:
                strong.append((row, col))
            elif neighbours == 1:
                weak.append((row, col))
        order = [strong[i] for i in self._rng.permutation(len(strong))]
        order += [weak[i] for i in self._rng.permutation(len(weak))]

        removed = 0
        for row, col in order:
            if removed >= wall_count:
                break
            if _passable_neighbours(result, row, col) == 0:
                continue
            result[row, col] = 0
            removed += 1

        final_components = count_components(result == 0)
        if final_components > initial_components:
            # Should never happen; fall back to the original maze to preserve connectivity.
            self.last_removed_count = 0
            return np.array(maze_matrix, dtype=np.uint8, copy=True)

        final_walls = int(np.count_nonzero(result == 1))
        self.last_removed_count = initial_walls - final_walls
        return result
