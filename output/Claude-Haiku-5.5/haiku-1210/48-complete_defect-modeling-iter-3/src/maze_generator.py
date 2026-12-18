"""Maze generation facade and wall removal.

Provides MazeGenerator (DFS and Prim generation plus wall removal) and
WallRemover (random wall removal with connectivity verification).
"""

from __future__ import annotations

import random
import time
from typing import Optional

import numpy as np

from algorithms.common import (
    NEIGHBOR_OFFSETS,
    coerce_int,
    is_fully_connected,
    normalize_point,
    normalize_size,
    to_open_mask,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINT, PATH_VALUE, SUPPORTED_GENERATORS, WALL_VALUE
from maze_validator import MazeValidator


class WallRemover:
    """Randomly remove interior walls while keeping the maze connected.

    Attributes:
        wall_count: Default number of walls to remove.
        rng: Random generator used to pick walls.
        removed_count: Number of walls actually removed by the last call.
        connectivity_verified: True if the result is fully connected (when the input was).
    """

    def __init__(self, wall_count: int = 0, rng: Optional[random.Random] = None) -> None:
        self.wall_count = wall_count
        self.rng = rng if rng is not None else random.Random()
        self.removed_count = 0
        self.connectivity_verified = False

    def remove(self, maze_matrix, wall_count: Optional[int] = None) -> np.ndarray:
        """Remove up to wall_count interior walls and return the new maze matrix.

        A wall is only removed if it touches at least one open cell, so removing it
        never isolates a new cell. Border walls are never removed.

        Raises:
            ValueError: If wall_count is negative or not an integer.
        """
        count = self.wall_count if wall_count is None else wall_count
        count = coerce_int(count, "wall_count")
        if count < 0:
            raise ValueError(f"wall_count must be non-negative, got {count}")

        grid = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = grid.shape
        initially_connected = is_fully_connected(to_open_mask(grid))

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if grid[r, c] == WALL_VALUE
        ]
        self.rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= count:
                break
            if self._has_open_neighbor(grid, r, c):
                grid[r, c] = PATH_VALUE
                removed += 1

        self.removed_count = removed
        if initially_connected:
            self.connectivity_verified = is_fully_connected(to_open_mask(grid))
        else:
            self.connectivity_verified = False
        return grid

    @staticmethod
    def _has_open_neighbor(grid: np.ndarray, r: int, c: int) -> bool:
        rows, cols = grid.shape
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == PATH_VALUE:
                return True
        return False


class MazeGenerator:
    """Generate mazes and post-process them.

    Attributes:
        seed: Default random seed (None for non-deterministic generation).
        size: Last generated (rows, columns).
        algorithm_name: Last generation algorithm name.
        generation_time: Last generation time in seconds.
        start_point: Last start coordinate [row, column].
        end_point: Last end coordinate [row, column].
        wall_remover: WallRemover used by remove_walls.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.size = None
        self.algorithm_name = None
        self.generation_time = 0.0
        self.start_point = None
        self.end_point = None
        self.wall_remover = WallRemover()

    def generate(self, algorithm, size, start_point=None, seed=None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Integer or (rows, columns). Even values are increased by one.
            start_point: [row, column] starting coordinate (default [0, 0]).
                Odd coordinates are snapped down to the cell grid.
            seed: Optional random seed for reproducible mazes.

        Returns:
            dict with keys success (bool), error (str or None), maze_matrix
            (numpy.ndarray uint8 or None), start_point, end_point, generation_time
            (seconds), algorithm and size.
        """
        result = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "size": None,
        }
        try:
            algo = _normalize_algorithm(algorithm)
            rows, cols = normalize_size(size)
            start = _resolve_start(start_point, rows, cols)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        rng = random.Random(seed if seed is not None else self.seed)
        began = time.perf_counter()
        try:
            if algo == "dfs":
                maze = DFSGenerator(rng).generate(rows, cols, start)
            else:
                maze = PrimGenerator(rng).generate(rows, cols, start)
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"Maze generation failed: {exc}"
            return result
        elapsed = time.perf_counter() - began

        end = (rows - 1, cols - 1)
        self.size = (rows, cols)
        self.algorithm_name = algo
        self.generation_time = elapsed
        self.start_point = list(start)
        self.end_point = list(end)

        result.update(
            success=True,
            maze_matrix=maze,
            start_point=list(start),
            end_point=list(end),
            generation_time=elapsed,
            algorithm=algo,
            size=[rows, cols],
        )
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Randomly remove wall_count walls and return the optimized maze.

        Raises:
            ValueError: If the maze is invalid or wall_count is not a non-negative integer.
        """
        validation = MazeValidator().validate(maze_matrix, check_connectivity=False)
        if not validation["valid"]:
            raise ValueError("Invalid maze matrix: " + "; ".join(validation["error_messages"]))
        return self.wall_remover.remove(np.asarray(maze_matrix), wall_count)


def _normalize_algorithm(algorithm) -> str:
    if not isinstance(algorithm, str):
        raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
    name = algorithm.strip().lower()
    if name not in SUPPORTED_GENERATORS:
        raise ValueError(
            f"Unsupported generation algorithm '{algorithm}'. "
            f"Supported: {', '.join(SUPPORTED_GENERATORS)}"
        )
    return name


def _resolve_start(start_point, rows: int, cols: int):
    """Validate the start point and snap it to the cell grid (even coordinates)."""
    if start_point is None:
        start_point = DEFAULT_START_POINT
    r, c = normalize_point(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
        )
    return r - r % 2, c - c % 2
