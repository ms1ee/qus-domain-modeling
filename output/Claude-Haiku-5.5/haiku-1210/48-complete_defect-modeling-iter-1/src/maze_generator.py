"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import (
    OPEN_VALUE,
    WALL_VALUE,
    count_open_components,
    in_bounds,
    normalize_matrix,
    open_neighbors,
    parse_coordinate,
)

MAX_CELLS_PER_SIDE = 1000


def parse_size(size):
    """Parse a maze size given as an int or a (rows, cols) pair of cell counts.

    Raises:
        ValueError: for missing, non-integer, non-positive or oversized values.
    """
    if size is None:
        raise ValueError("size must be provided")
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        rows, cols = size
    else:
        rows = cols = size
    dims = []
    for value in (rows, cols):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"size must contain integers, got {value!r}")
        if value <= 0:
            raise ValueError(f"size must be positive, got {value}")
        if value > MAX_CELLS_PER_SIDE:
            raise ValueError(f"size must not exceed {MAX_CELLS_PER_SIDE} cells per side, got {value}")
        dims.append(int(value))
    return dims[0], dims[1]


class MazeGenerator:
    """Generates mazes with DFS or Prim's algorithm and removes walls on request.

    Size semantics: ``size`` is the number of logical cells (rows, cols). The
    returned maze matrix has shape (2*rows+1, 2*cols+1) with border walls, where
    values 0 are open passages and 1 are walls.

    Coordinates: ``start_point`` input is a logical cell coordinate ([0, 0] by default).
    The returned ``start_point`` and ``end_point`` are matrix coordinates [row, column].
    """

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None):
        self.config = config
        self.last_error = None
        self.last_removed_count = 0
        self.last_connectivity_verified = False

    def generate(self, algorithm=None, size=None, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim" (defaults to config value or "dfs").
            size: int or (rows, cols) number of logical cells.
            start_point: [row, column] logical cell start (default [0, 0]).
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys: success, algorithm, maze_matrix, start_point, end_point,
            generation_time, size, error.
        """
        if algorithm is None and self.config is not None:
            algorithm = self.config.get("default_algorithm", "dfs")
        if size is None and self.config is not None:
            size = self.config.get("default_size", [10, 10])

        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
            "error": None,
        }

        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.GENERATORS:
            result["error"] = f"unsupported algorithm {algorithm!r}; choose from dfs, prim"
            return result
        result["algorithm"] = name

        try:
            rows, cols = parse_size(size)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        try:
            start_cell = parse_coordinate(start_point if start_point is not None else [0, 0], "start_point")
        except ValueError as exc:
            result["error"] = str(exc)
            return result
        if not in_bounds(start_cell, (rows, cols)):
            result["error"] = f"start_point {list(start_cell)} is out of bounds for {rows}x{cols} cell grid"
            return result

        rng = random.Random(seed)
        generator = self.GENERATORS[name](rows, cols, rng)
        started = time.perf_counter()
        maze = generator.generate(start_cell)
        elapsed = time.perf_counter() - started

        end_cell = (rows - 1, cols - 1)
        result.update(
            success=True,
            maze_matrix=maze,
            start_point=[2 * start_cell[0] + 1, 2 * start_cell[1] + 1],
            end_point=[2 * end_cell[0] + 1, 2 * end_cell[1] + 1],
            generation_time=float(elapsed),
            size=(rows, cols),
        )
        self.last_error = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls and verify connectivity afterwards.

        A wall is only removed when it touches at least two open cells, so removing
        it can never disconnect open regions. Border walls are never removed.

        Args:
            maze_matrix: original maze matrix.
            wall_count: number of walls to attempt to remove (non-negative int).
            seed: optional random seed.

        Returns:
            Optimized uint8 maze matrix, or None when the inputs are invalid
            (in which case ``last_error`` describes the problem).
            After the call, ``last_removed_count`` holds the number of walls removed
            (verified by counting) and ``last_connectivity_verified`` reports whether
            the connectivity check passed.
        """
        self.last_error = None
        self.last_removed_count = 0
        self.last_connectivity_verified = False

        arr, errors = normalize_matrix(maze_matrix)
        if errors:
            self.last_error = "invalid maze matrix: " + "; ".join(errors)
            return None
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)) or wall_count < 0:
            self.last_error = f"wall_count must be a non-negative integer, got {wall_count!r}"
            return None

        optimized = arr.copy()
        rows, cols = optimized.shape
        components_before = count_open_components(optimized)
        walls_before = int(np.sum(optimized == WALL_VALUE))

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if optimized[row, col] == WALL_VALUE and len(open_neighbors(optimized, (row, col))) >= 2:
                    candidates.append((row, col))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        attempted = 0
        for cell in candidates:
            if attempted >= wall_count:
                break
            optimized[cell] = OPEN_VALUE
            attempted += 1

        walls_after = int(np.sum(optimized == WALL_VALUE))
        self.last_removed_count = walls_before - walls_after
        components_after = count_open_components(optimized)
        self.last_connectivity_verified = components_after <= components_before

        if wall_count > 0 and self.last_removed_count == 0:
            self.last_error = "no removable interior walls found"
        elif self.last_removed_count < wall_count:
            self.last_error = (
                f"only {self.last_removed_count} of {wall_count} requested walls could be removed"
            )
        if not self.last_connectivity_verified:
            self.last_error = "connectivity check failed after wall removal"
        return optimized
