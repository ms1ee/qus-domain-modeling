"""Maze generation facade plus wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINT, PATH_VALUE, SUPPORTED_GENERATORS, WALL_VALUE
from utils.grid import (NEIGHBOR_OFFSETS, count_open_regions, in_bounds, normalize_size,
                        parse_point, snap_to_cell, to_maze_array)


def connect_point_to_lattice(maze, point, cell):
    """Open a requested coordinate and carve an L-shaped link to a lattice cell.

    The link only opens tiles, so the existing maze stays connected and the
    requested coordinate remains exactly as given.

    Args:
        maze: Maze matrix (modified in place).
        point: (row, col) requested coordinate.
        cell: (row, col) lattice cell the point must connect to.
    """
    row, col = point
    maze[row, col] = PATH_VALUE
    target_row, target_col = cell
    while row != target_row:
        row += 1 if target_row > row else -1
        maze[row, col] = PATH_VALUE
    while col != target_col:
        col += 1 if target_col > col else -1
        maze[row, col] = PATH_VALUE


def _size_to_pair(size):
    """Accept an integer side length (square maze) or a (rows, columns) pair."""
    if isinstance(size, (int, np.integer)) and not isinstance(size, (bool, np.bool_)):
        return (int(size), int(size))
    return size


class MazeGenerator:
    """Generates mazes with DFS or Prim and optionally removes walls."""

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.size = None
        self.start_point = None

    def generate(self, algorithm, size, start_point=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: (rows, columns) pair, or a single integer for a square maze.
                Even dimensions are increased by one so that the maze has a
                proper cell lattice.
            start_point: [row, column] start coordinate (default [0, 0]).
                The returned start_point is exactly this coordinate; it is
                opened and linked to the maze so the maze stays connected.
                The end point is the far corner [rows-1, cols-1], which is
                also opened and linked.

        Returns:
            dict with maze_matrix (numpy.ndarray uint8, values 0/1),
            start_point ([row, col]), end_point ([row, col]),
            generation_time (float seconds), algorithm, shape, requested_start_point
            and error (str or None).
        """
        try:
            return self._generate(algorithm, size, start_point)
        except Exception as exc:  # keep the program alive on unexpected failures
            return self._error_result(algorithm, f"unexpected error during maze generation: {exc}")

    def _generate(self, algorithm, size, start_point):
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in SUPPORTED_GENERATORS:
            return self._error_result(
                algorithm, f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'")

        rows, cols, error = normalize_size(_size_to_pair(size))
        if error:
            return self._error_result(name, error)
        self.size = (rows, cols)

        requested = DEFAULT_START_POINT if start_point is None else start_point
        start, error = parse_point(requested, "start_point")
        if error:
            return self._error_result(name, error)
        if not in_bounds(start, (rows, cols)):
            return self._error_result(
                name, f"start_point {list(start)} is out of bounds for maze of shape ({rows}, {cols})")

        start_cell = snap_to_cell(start, rows, cols)
        end = (rows - 1, cols - 1)
        end_cell = (rows - 2, cols - 2)

        generator = DFSGenerator(self.rng) if name == "dfs" else PrimGenerator(self.rng)
        began = time.perf_counter()
        maze = np.array(generator.generate(rows, cols, start_cell), dtype=np.uint8)
        connect_point_to_lattice(maze, start, start_cell)
        connect_point_to_lattice(maze, end, end_cell)
        elapsed = time.perf_counter() - began

        self.start_point = [int(start[0]), int(start[1])]
        return {
            "maze_matrix": maze,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": float(elapsed),
            "algorithm": name,
            "shape": [rows, cols],
            "requested_start_point": [int(start[0]), int(start[1])],
            "error": None,
        }

    @staticmethod
    def _error_result(algorithm, message):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "shape": None,
            "requested_start_point": None,
            "error": message,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open interior walls that connect at least two open cells.

        Only walls with two or more open orthogonal neighbours are removed,
        which creates alternative routes without disconnecting the maze. The
        result is verified: the number of walls must drop by exactly the number
        removed and the number of open regions must not increase.

        Args:
            maze_matrix: 2-D maze array (0 path, 1 wall).
            wall_count: Number of walls to remove (non-negative int), or a
                float ratio in [0, 1] of the existing walls to remove.

        Returns:
            numpy.ndarray (uint8) with the optimized maze.

        Raises:
            ValueError: For invalid wall_count or maze matrix.
            RuntimeError: If verification of the post-processing fails.
        """
        arr, error = to_maze_array(maze_matrix)
        if error:
            raise ValueError(error)

        if isinstance(wall_count, (bool, np.bool_)):
            raise ValueError("wall_count must be a non-negative number")
        if isinstance(wall_count, (float, np.floating)):
            if not 0.0 <= float(wall_count) <= 1.0:
                raise ValueError(f"wall_count ratio must be between 0 and 1, got {wall_count}")
            requested = int(round(float(wall_count) * int(np.count_nonzero(arr == WALL_VALUE))))
        elif isinstance(wall_count, (int, np.integer)):
            if wall_count < 0:
                raise ValueError(f"wall_count must be a non-negative integer, got {wall_count}")
            requested = int(wall_count)
        else:
            raise ValueError("wall_count must be a non-negative integer or a ratio")

        result = arr.copy()
        rows, cols = result.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == WALL_VALUE:
                    open_count = sum(
                        1 for d_r, d_c in NEIGHBOR_OFFSETS if result[row + d_r, col + d_c] == PATH_VALUE)
                    if open_count >= 2:
                        candidates.append((row, col))

        regions_before = count_open_regions(arr)
        count = min(requested, len(candidates))
        chosen = self.rng.sample(candidates, count) if count else []
        for row, col in chosen:
            result[row, col] = PATH_VALUE

        walls_before = int(np.count_nonzero(arr == WALL_VALUE))
        walls_after = int(np.count_nonzero(result == WALL_VALUE))
        if walls_before - walls_after != len(chosen):
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_open_regions(result) > regions_before:
            raise RuntimeError("wall removal verification failed: connectivity was broken")
        return result
