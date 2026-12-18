"""High level maze generation facade with wall removal post-processing."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_utils import (OPEN, WALL, bfs_distances, count_components, parse_point,
                        validate_maze_matrix)


def parse_size(size):
    """Parse a maze size given as int (square) or (rows, cols) cell counts.

    Returns:
        ((cell_rows, cell_cols), None) or (None, error_message).
    """
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            return None, f"Maze size must be an integer or a pair (rows, cols), got {size!r}."
        dims = list(size)
    else:
        dims = [size, size]
    for d in dims:
        if isinstance(d, bool) or not isinstance(d, (int, np.integer)):
            return None, f"Maze size must be integer dimensions, got {d!r}."
        if d < 1:
            return None, f"Maze size must be a positive integer, got {d}."
    return (int(dims[0]), int(dims[1])), None


class MazeGenerator:
    """Facade for maze generation and post-processing.

    The ``size`` argument is the number of cells per dimension; the resulting
    maze matrix has shape (2*size+1) so that walls surround every cell.
    """

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.last_removed_count = 0

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: cells per dimension (int) or (rows, cols) tuple.
            start_point: [row, col] in matrix coordinates; defaults to [0, 0].
                Points are snapped to the nearest cell position.

        Returns:
            dict with keys maze_matrix, start_point, end_point, generation_time,
            success and error.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.GENERATORS:
            return self._failure(algorithm, f"Unknown generation algorithm {algorithm!r}; "
                                            "choose 'dfs' or 'prim'.")
        dims, error = parse_size(size)
        if error:
            return self._failure(name, error)
        cell_rows, cell_cols = dims
        matrix_shape = (2 * cell_rows + 1, 2 * cell_cols + 1)

        if start_point is None:
            start_point = [0, 0]
        start, error = parse_point(start_point, matrix_shape, "Start point")
        if error:
            return self._failure(name, error)
        start_cell = (min(start[0] // 2, cell_rows - 1), min(start[1] // 2, cell_cols - 1))
        snapped_start = (2 * start_cell[0] + 1, 2 * start_cell[1] + 1)

        t0 = time.perf_counter()
        generator = self.GENERATORS[name](self.rng)
        maze = generator.generate(cell_rows, cell_cols, start_cell)
        elapsed = time.perf_counter() - t0

        distances = bfs_distances(maze, snapped_start)
        end = max(distances, key=lambda node: distances[node])

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": list(snapped_start),
            "end_point": list(end),
            "generation_time": float(elapsed),
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls while preserving connectivity.

        A wall is only removed when it separates two open cells, and the
        number of connected open regions is re-verified after each removal.
        The number of walls actually removed is stored in
        ``self.last_removed_count``.

        Raises:
            ValueError: if the matrix or wall_count is invalid.
        """
        arr, error = validate_maze_matrix(maze_matrix)
        if error:
            raise ValueError(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}.")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}.")

        result = arr.copy()
        rows, cols = result.shape
        components_before = count_components(result)
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL:
                    continue
                vertical = result[r - 1, c] == OPEN and result[r + 1, c] == OPEN
                horizontal = result[r, c - 1] == OPEN and result[r, c + 1] == OPEN
                if vertical or horizontal:
                    candidates.append((r, c))
        self.rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if result[r, c] != WALL:
                continue
            result[r, c] = OPEN
            if count_components(result) > components_before:
                result[r, c] = WALL  # revert: connectivity would break
                continue
            removed += 1

        self.last_removed_count = removed
        return result
