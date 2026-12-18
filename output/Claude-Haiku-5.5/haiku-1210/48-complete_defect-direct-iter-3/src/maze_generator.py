"""Maze generation facade and post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.common import default_end_point, normalize_point, normalize_size, snap_to_cell
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import DEFAULT_START_POINT, GENERATOR_ALGORITHMS, PASSAGE, WALL
from maze_validator import reachable_cells


def remove_random_walls(maze_matrix, wall_count, rng=None):
    """Randomly open interior walls while preserving connectivity.

    Only interior walls (not on the outer border) are candidates. Opening a wall
    never disconnects passages, and the function verifies that the set of cells
    reachable from the first passage is not reduced. If fewer interior walls exist
    than requested, as many as possible are removed.

    Args:
        maze_matrix: 2-D matrix of 0 and 1.
        wall_count: Number of walls to remove (non-negative integer).
        rng: Optional random.Random instance.

    Returns:
        numpy.ndarray: New uint8 maze matrix with walls removed.

    Raises:
        ValueError: On invalid wall_count or invalid maze matrix.
    """
    if rng is None:
        rng = random.Random()
    if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
        raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")
    if wall_count < 0:
        raise ValueError(f"wall_count must be non-negative, got {wall_count}")

    try:
        grid = np.asarray(maze_matrix)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from None
    if grid.size == 0:
        raise ValueError("maze matrix is empty")
    if grid.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {grid.ndim} dimension(s)")
    if grid.dtype != np.bool_ and not np.issubdtype(grid.dtype, np.number):
        raise ValueError(f"maze matrix must contain numeric values, got dtype {grid.dtype}")
    if not np.isin(grid, (PASSAGE, WALL)).all():
        raise ValueError("maze matrix values must be 0 (passage) or 1 (wall)")

    original = grid.astype(np.uint8)
    result = original.copy()
    rows, cols = result.shape

    open_positions = np.argwhere(result == PASSAGE)
    if open_positions.size == 0:
        raise ValueError("maze matrix contains no passages")
    start = (int(open_positions[0][0]), int(open_positions[0][1]))

    walls_before = int(np.count_nonzero(result == WALL))
    reachable_before = len(reachable_cells(original, start))

    candidates = [
        (int(r), int(c))
        for r, c in np.argwhere(result == WALL)
        if 0 < r < rows - 1 and 0 < c < cols - 1
    ]
    rng.shuffle(candidates)
    selected = candidates[:wall_count]
    for row, col in selected:
        result[row, col] = PASSAGE

    # Verification: wall count decreased by exactly the number removed,
    # and connectivity of the starting region did not shrink.
    walls_after = int(np.count_nonzero(result == WALL))
    if walls_before - walls_after != len(selected):
        return original
    if len(reachable_cells(result, start)) < reachable_before:
        return original
    return result


class MazeGenerator:
    """Generates mazes with DFS or Prim's algorithm and post-processes them."""

    def __init__(self, seed=None):
        """Create a generator.

        Args:
            seed: Optional seed for reproducible mazes.
        """
        self._rng = random.Random(seed)
        self._generators = {"dfs": generate_dfs, "prim": generate_prim}

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Positive integer (square) or (rows, cols) pair.
            start_point: Optional [row, column] start; defaults to [0, 0].
                Odd coordinates are snapped to the enclosing cell.

        Returns:
            dict: success, algorithm, maze_matrix (numpy.ndarray uint8),
            start_point, end_point, generation_time (seconds), statistics, error.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        if name not in self._generators:
            return self._failure(
                name,
                f"unsupported generation algorithm {algorithm!r}; choose from {GENERATOR_ALGORITHMS}",
            )
        try:
            rows, cols = normalize_size(size)
            requested = list(DEFAULT_START_POINT) if start_point is None else start_point
            start = normalize_point(requested, rows, cols, "start_point")
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))

        start = snap_to_cell(start)
        end = default_end_point(rows, cols)

        began = time.perf_counter()
        maze = self._generators[name](rows, cols, start, self._rng)
        elapsed = time.perf_counter() - began

        wall_count = int(np.count_nonzero(maze == WALL))
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": start,
            "end_point": end,
            "generation_time": elapsed,
            "statistics": {
                "rows": rows,
                "cols": cols,
                "generation_time": elapsed,
                "wall_count": wall_count,
                "passage_count": int(maze.size - wall_count),
            },
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove walls while keeping the maze connected.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to remove.

        Returns:
            numpy.ndarray: Optimized uint8 maze matrix.

        Raises:
            ValueError: If the inputs are invalid.
        """
        return remove_random_walls(maze_matrix, wall_count, self._rng)
