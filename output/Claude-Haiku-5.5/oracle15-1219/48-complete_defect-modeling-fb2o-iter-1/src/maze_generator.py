"""Maze generation facade plus wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.generator_common import cell_to_matrix
from algorithms.prim_generator import PrimGenerator
from algorithms.search_common import (
    count_open_components,
    get_open_neighbors,
    normalize_point,
    validate_maze_array,
)
from config import (
    DEFAULT_START_POINT,
    MAX_MAZE_SIZE,
    MAZE_PATH_VALUE,
    MAZE_WALL_VALUE,
    MIN_MAZE_SIZE,
    SUPPORTED_GENERATORS,
)


class MazeGenerator:
    """Generate perfect mazes and post-process them by removing walls.

    Conventions:
        * ``size`` is the number of cells per side; the matrix side is 2*size+1.
        * ``start_point`` is given in cell coordinates [row, column] (default [0, 0]).
        * Returned ``start_point``/``end_point`` and all path coordinates are in
          matrix coordinates [row, column]. The end point is the bottom-right cell.
    """

    def __init__(self, seed=None):
        self.algorithm_name = None
        self.size = None
        self.start_point = None
        self.generation_time = 0.0
        self.removed_wall_count = 0
        self.walls_removed_verified = False
        self.connectivity_verified = False
        self._rng = random.Random(seed)
        self._generators = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side (positive integer).
            start_point: optional [row, column] start cell (default [0, 0]).
            seed: optional random seed for reproducible output.

        Returns:
            dict with keys success, algorithm, size, maze_matrix (uint8 ndarray),
            start_point, end_point, generation_time; on failure success is False
            and an ``error`` message is provided.
        """
        try:
            name = self._normalize_algorithm(algorithm)
            cell_count = self._validate_size(size)
            start_cell = self._resolve_start(start_point, cell_count)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc), algorithm)

        rng = random.Random(seed) if seed is not None else self._rng
        generator = self._generators[name]()
        began = time.perf_counter()
        maze = generator.generate(cell_count, start_cell, rng)
        elapsed = time.perf_counter() - began

        end_cell = (cell_count - 1, cell_count - 1)
        start_matrix = list(cell_to_matrix(start_cell))
        end_matrix = list(cell_to_matrix(end_cell))

        self.algorithm_name = name
        self.size = cell_count
        self.start_point = start_matrix
        self.generation_time = elapsed
        return {
            "success": True,
            "algorithm": name,
            "size": cell_count,
            "maze_matrix": maze,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": float(elapsed),
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the open area connected.

        Args:
            maze_matrix: original maze matrix (not modified).
            wall_count: maximum number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with the optimized maze. Attributes
            ``removed_wall_count``, ``walls_removed_verified`` and
            ``connectivity_verified`` record the verification outcome.

        Raises:
            TypeError / ValueError with a descriptive message on invalid input.
        """
        maze = validate_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze == MAZE_WALL_VALUE))
        base_components = count_open_components(maze)
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == MAZE_WALL_VALUE
        ]
        rng = random.Random(seed) if seed is not None else self._rng
        rng.shuffle(candidates)

        removed = 0
        for pos in candidates:
            if removed >= wall_count:
                break
            if not get_open_neighbors(maze, pos):
                continue
            maze[pos] = MAZE_PATH_VALUE
            if count_open_components(maze) > base_components:
                maze[pos] = MAZE_WALL_VALUE
                continue
            removed += 1

        walls_after = int(np.count_nonzero(maze == MAZE_WALL_VALUE))
        self.removed_wall_count = removed
        self.connectivity_verified = count_open_components(maze) <= base_components
        self.walls_removed_verified = walls_after == walls_before - removed and (
            removed > 0 or wall_count == 0
        )
        return maze

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise TypeError(f"Algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower()
        if name not in SUPPORTED_GENERATORS:
            raise ValueError(
                f"Unsupported generator {algorithm!r}; choose from {SUPPORTED_GENERATORS}"
            )
        return name

    @staticmethod
    def _validate_size(size):
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise TypeError(f"Maze size must be an integer, got {type(size).__name__}")
        size = int(size)
        if size < MIN_MAZE_SIZE:
            raise ValueError(
                f"Maze size must be a positive integer (>= {MIN_MAZE_SIZE}), got {size}"
            )
        if size > MAX_MAZE_SIZE:
            raise ValueError(f"Maze size must not exceed {MAX_MAZE_SIZE}, got {size}")
        return size

    @staticmethod
    def _resolve_start(start_point, cell_count):
        point = DEFAULT_START_POINT if start_point is None else start_point
        row, col = normalize_point(point, "start_point")
        if not (0 <= row < cell_count and 0 <= col < cell_count):
            raise ValueError(
                f"start_point {[row, col]} is out of bounds for a maze with "
                f"{cell_count}x{cell_count} cells"
            )
        return (row, col)

    @staticmethod
    def _error(message, algorithm):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
