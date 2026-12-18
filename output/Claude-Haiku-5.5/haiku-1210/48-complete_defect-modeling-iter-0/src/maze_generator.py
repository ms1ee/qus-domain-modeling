"""Maze generation facade and wall-removal post-processing."""
import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import bfs_distances, check_matrix_format, count_components, is_integer

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


def _parse_size(size):
    """Convert ``size`` into (rows, cols) cell counts. Raises ValueError when invalid."""
    if is_integer(size):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list)) and len(size) == 2 and all(is_integer(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError("size must be a positive integer or a (rows, columns) pair of integers")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {size}")
    return rows, cols


def _parse_start(start_point, rows, cols):
    """Validate a cell-space start point. Returns (row, col) or raises ValueError."""
    if isinstance(start_point, (str, bytes, dict)):
        raise ValueError("start_point must be a [row, column] pair")
    try:
        seq = list(start_point)
    except TypeError:
        raise ValueError("start_point must be a [row, column] pair")
    if len(seq) != 2 or not all(is_integer(v) for v in seq):
        raise ValueError(f"start_point must contain two integers, got {start_point}")
    r, c = int(seq[0]), int(seq[1])
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"start_point {[r, c]} is out of bounds for {rows}x{cols} cell grid")
    return r, c


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls for post-processing.

    Coordinates:
        ``start_point`` input is in cell space (default [0, 0]).
        Returned ``start_point`` / ``end_point`` are in matrix space, i.e. the
        open cells of the returned maze matrix, so they can be fed directly
        into the pathfinder.
    """

    def __init__(self, seed=None):
        self.seed = seed
        self.last_removed_count = 0

    @staticmethod
    def supported_algorithms():
        """Return the list of supported generation algorithm names."""
        return sorted(GENERATORS)

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side (int) or (rows, cols). The matrix
                shape is (2*rows+1, 2*cols+1).
            start_point: [row, col] cell-space starting point (default [0, 0]).
            seed: optional random seed.

        Returns:
            dict with keys maze_matrix (uint8 ndarray), start_point, end_point,
            generation_time, algorithm, size, error (None on success).
        """
        began = time.perf_counter()
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in GENERATORS:
            return self._failure(f"unsupported algorithm {algorithm!r}; choose from {self.supported_algorithms()}")
        try:
            rows, cols = _parse_size(size)
        except ValueError as exc:
            return self._failure(str(exc))
        if start_point is None:
            start_point = [0, 0]
        try:
            sr, sc = _parse_start(start_point, rows, cols)
        except ValueError as exc:
            return self._failure(str(exc))

        used_seed = seed if seed is not None else self.seed
        try:
            generator = GENERATORS[name](seed=used_seed)
            matrix = np.array(generator.generate(rows, cols, (sr, sc)), dtype=np.uint8, copy=True)
        except (ValueError, MemoryError) as exc:
            return self._failure(f"generation failed: {exc}")

        start_matrix = (2 * sr + 1, 2 * sc + 1)
        dists = bfs_distances(matrix, start_matrix)
        end_matrix = max(dists, key=dists.get)
        elapsed = time.perf_counter() - began

        return {
            "maze_matrix": matrix,
            "start_point": [start_matrix[0], start_matrix[1]],
            "end_point": [int(end_matrix[0]), int(end_matrix[1])],
            "generation_time": float(elapsed),
            "algorithm": name,
            "size": (rows, cols),
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        Only interior walls lying between two open cells are candidates. Each
        removal is verified; removals that would disconnect open regions are
        reverted.

        Args:
            maze_matrix: original maze (ndarray of 0/1).
            wall_count: number of walls to remove.
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with the optimized maze. The number of
            removed walls is stored in ``self.last_removed_count``.

        Raises:
            ValueError: on invalid input (clear error message).
        """
        errors = check_matrix_format(maze_matrix)
        if errors:
            raise ValueError(errors[0])
        if not is_integer(wall_count) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")
        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        if not np.any(maze == 0):
            raise ValueError("maze has no open cells")

        rows, cols = maze.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != 1:
                    continue
                vertical = maze[r - 1, c] == 0 and maze[r + 1, c] == 0
                horizontal = maze[r, c - 1] == 0 and maze[r, c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = random.Random(seed if seed is not None else self.seed)
        rng.shuffle(candidates)
        components_before = count_components(maze)
        original_walls = int(np.count_nonzero(maze == 1))

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            maze[r, c] = 0
            if count_components(maze) > components_before:
                maze[r, c] = 1  # revert: this removal broke connectivity
                continue
            removed += 1

        remaining_walls = int(np.count_nonzero(maze == 1))
        if original_walls - remaining_walls != removed:
            raise ValueError("wall removal verification failed")
        self.last_removed_count = removed
        return maze

    @staticmethod
    def _failure(message):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "size": None,
            "error": message,
        }
