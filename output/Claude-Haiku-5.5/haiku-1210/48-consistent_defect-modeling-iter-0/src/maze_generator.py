"""High-level maze generation API and wall post-processing."""

import random
import time

import numpy as np

from config import (
    DFS_DEFAULT_START,
    DFS_DTYPE,
    PATH_VALUE,
    PRIM_DEFAULT_START,
    SUPPORTED_GENERATORS,
    WALL_VALUE,
)
from algorithms.common import (
    bfs_farthest,
    check_maze_matrix,
    count_open_components,
    parse_point,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


def _parse_size(size):
    """Return (rows, cols) cell counts from an int or a (rows, cols) pair."""
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a pair (rows, cols)")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif (isinstance(size, (tuple, list)) and len(size) == 2
          and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size)):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a pair (rows, cols), got %r" % (size,))
    if rows <= 0 or cols <= 0:
        raise ValueError("size must be positive, got %r" % (size,))
    return rows, cols


def _start_to_cell(start, rows, cols):
    """Map a matrix coordinate to the cell it belongs to (x // 2, clamped)."""
    return min(start[0] // 2, rows - 1), min(start[1] // 2, cols - 1)


def _removable_walls(maze_matrix):
    """Walls whose opposite neighbours are both open (i.e. between two path cells)."""
    rows, cols = maze_matrix.shape
    candidates = []
    for row in range(1, rows - 1):
        for col in range(1, cols - 1):
            if maze_matrix[row, col] != WALL_VALUE:
                continue
            vertical = maze_matrix[row - 1, col] == PATH_VALUE and maze_matrix[row + 1, col] == PATH_VALUE
            horizontal = maze_matrix[row, col - 1] == PATH_VALUE and maze_matrix[row, col + 1] == PATH_VALUE
            if vertical or horizontal:
                candidates.append((row, col))
    return candidates


class WallRemover:
    """Randomly opens walls that separate two adjacent path cells."""

    def __init__(self, rng=None, seed=None):
        self._rng = rng if rng is not None else random.Random(seed)
        self.wall_count = 0
        self.removed_count = 0

    def remove(self, wall_count, maze_matrix):
        """Return a copy of ``maze_matrix`` with about ``wall_count`` walls opened."""
        check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer, got %r" % (wall_count,))
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative, got %d" % wall_count)

        self.wall_count = int(wall_count)
        candidates = _removable_walls(maze_matrix)
        count = min(self.wall_count, len(candidates))
        chosen = self._rng.sample(candidates, count) if count else []

        result = maze_matrix.copy()
        for row, col in chosen:
            result[row, col] = PATH_VALUE
        self.removed_count = count

        before = count_open_components(maze_matrix)
        after = count_open_components(result)
        if after > before:
            raise RuntimeError("wall removal disconnected the maze (%d -> %d regions)" % (before, after))
        return result


class MazeGenerator:
    """Facade for generating mazes and post-processing them.

    ``size`` is the number of cells per side (an int or (rows, cols)); the
    returned matrix has shape (2*rows+1, 2*cols+1). ``start_point`` is a
    matrix coordinate; any position inside a cell maps to that cell.
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.size = None
        self.start_point = None
        self.generation_time = 0.0
        self.memory = []
        self.wall_remover = WallRemover(rng=self._rng)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze with "dfs" or "prim".

        Returns a dict with keys maze_matrix, start_point, end_point,
        generation_time and algorithm.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_GENERATORS:
            raise ValueError(
                "Unsupported generator %r; choose from %s" % (algorithm, SUPPORTED_GENERATORS)
            )
        key = algorithm.lower()
        rows, cols = _parse_size(size)
        shape = (2 * rows + 1, 2 * cols + 1)

        default = DFS_DEFAULT_START if key == "dfs" else PRIM_DEFAULT_START
        requested = default if start_point is None else start_point
        start = parse_point(requested, "start_point", shape)
        start_cell = _start_to_cell(start, rows, cols)

        began = time.perf_counter()
        if key == "dfs":
            generator = DFSGenerator(rows, cols, rng=self._rng)
            matrix = generator.generate(start_cell)
            self.memory = list(generator.memory)
        else:
            generator = PrimGenerator(rows, cols, rng=self._rng)
            matrix = generator.generate(start_cell)
            self.memory = list(generator.memory)
        elapsed = time.perf_counter() - began

        start_point_matrix = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
        end_cell, _ = bfs_farthest(matrix, tuple(start_point_matrix))
        end_point_matrix = [end_cell[0], end_cell[1]]

        self.size = (rows, cols)
        self.start_point = start_point_matrix
        self.generation_time = elapsed
        return {
            "maze_matrix": matrix,
            "start_point": start_point_matrix,
            "end_point": end_point_matrix,
            "generation_time": elapsed,
            "algorithm": key,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Open ``wall_count`` (±1) walls between adjacent path cells.

        Returns the optimized matrix (1 becomes 0 for the removed walls).
        """
        return self.wall_remover.remove(wall_count, maze_matrix)
