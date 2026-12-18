"""Maze generation facade and post-processing (wall removal).

Coordinate conventions:
    * ``size`` is the maze dimension: the returned maze matrix has shape
      ``(size, size)``. Logical cells are placed on the odd-indexed grid of
      that matrix; any extra border row/column is filled with walls.
    * ``start_point`` passed to :meth:`MazeGenerator.generate` is given in
      logical cell coordinates (``0 .. cells-1``), where ``cells = (size-1)//2``.
    * The returned ``start_point`` and ``end_point`` are matrix coordinates
      (``[2*row+1, 2*col+1]``) that can be used directly with the solvers.
    * Values: 0 = path, 1 = wall.
"""

from __future__ import annotations

import random
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import (
    count_open_components,
    parse_coordinate,
    validate_matrix,
    validate_size,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DFS_DEFAULT_START,
    GENERATION_ALGORITHMS,
    PATH,
    PRIM_DEFAULT_START,
    WALL,
)


class MazeGenerator:
    """Generate perfect mazes and optionally remove walls."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.algorithm: Optional[str] = None
        self.size: Optional[int] = None
        self.start_point: Optional[list] = None
        self.memory: list = []
        self.generation_time: float = 0.0
        self.wall_count: int = 0
        self.removed_count: int = 0

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def generate(
        self, algorithm: str, size: int, start_point: Any = None
    ) -> Dict[str, Any]:
        """Generate a maze of shape ``(size, size)``.

        Args:
            algorithm: "dfs" or "prim".
            size: maze dimension (positive integer).
            start_point: optional ``[row, col]`` logical cell coordinate.
                Defaults to ``[0, 0]`` for DFS and ``[1, 1]`` for PRIM (falls
                back to ``[0, 0]`` when out of range).

        Returns:
            dict with ``success``, ``algorithm``, ``size``, ``maze_shape``,
            ``maze_matrix``, ``start_point``, ``end_point`` (matrix
            coordinates), ``generation_time`` and ``error`` (None on success).
        """
        try:
            algo = self._normalize_algorithm(algorithm)
            size_value = validate_size(size)
            cells = max(1, (size_value - 1) // 2)
            start_cell = self._resolve_start(algo, cells, start_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        if algo == "dfs":
            result = generate_dfs_maze(cells, start_cell, self.rng)
        else:
            result = generate_prim_maze(cells, start_cell, self.rng)

        maze = self._fit_to_size(result["maze_matrix"], size_value)
        start_matrix = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
        end_matrix = [2 * (cells - 1) + 1, 2 * (cells - 1) + 1]

        self.algorithm = algo
        self.size = size_value
        self.start_point = start_matrix
        self.memory = result["memory"]
        self.generation_time = float(result["generation_time"])

        return {
            "success": True,
            "algorithm": algo,
            "size": size_value,
            "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
            "maze_matrix": maze,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": self.generation_time,
            "error": None,
        }

    # ------------------------------------------------------------------
    # Post-processing
    # ------------------------------------------------------------------
    def remove_walls(self, maze_matrix: np.ndarray, wall_count: int) -> np.ndarray:
        """Randomly remove interior walls that lie between two path cells.

        Only walls with path cells on both opposite sides (horizontally or
        vertically) are eligible, so the border is preserved. Removing walls
        never disconnects the maze; connectivity is verified after removal.

        Args:
            maze_matrix: original maze matrix (0 = path, 1 = wall).
            wall_count: number of walls to remove.

        Returns:
            A new maze matrix with the selected walls opened (1 -> 0).

        Raises:
            TypeError / ValueError: for invalid inputs.
        """
        matrix = validate_matrix(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise TypeError(
                f"wall_count must be an integer, got {type(wall_count).__name__}"
            )
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        height, width = matrix.shape
        result = np.array(matrix, copy=True)

        candidates = []
        for row in range(1, height - 1):
            for col in range(1, width - 1):
                if result[row, col] != WALL:
                    continue
                horizontal = result[row, col - 1] == PATH and result[row, col + 1] == PATH
                vertical = result[row - 1, col] == PATH and result[row + 1, col] == PATH
                if horizontal or vertical:
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        chosen = self.rng.sample(candidates, count) if count > 0 else []
        for row, col in chosen:
            result[row, col] = PATH

        before = count_open_components(matrix)
        after = count_open_components(result)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")

        self.wall_count = int(wall_count)
        self.removed_count = count
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string")
        algo = algorithm.strip().lower()
        if algo not in GENERATION_ALGORITHMS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; "
                "choose from dfs, prim"
            )
        return algo

    @staticmethod
    def _resolve_start(algo: str, cells: int, start_point: Any) -> Tuple[int, int]:
        if start_point is None:
            default = DFS_DEFAULT_START if algo == "dfs" else PRIM_DEFAULT_START
            if not (0 <= default[0] < cells and 0 <= default[1] < cells):
                default = (0, 0)
            return default
        row, col = parse_coordinate(start_point, "start_point")
        if not (0 <= row < cells and 0 <= col < cells):
            raise ValueError(
                f"start_point {[row, col]} is out of bounds for a maze with "
                f"{cells}x{cells} logical cells (valid range 0..{cells - 1})"
            )
        return row, col

    @staticmethod
    def _fit_to_size(maze: np.ndarray, size: int) -> np.ndarray:
        """Pad (with walls) or crop the generated matrix to ``(size, size)``."""
        if maze.shape == (size, size):
            return maze
        fitted = np.full((size, size), WALL, dtype=maze.dtype)
        rows = min(size, maze.shape[0])
        cols = min(size, maze.shape[1])
        fitted[:rows, :cols] = maze[:rows, :cols]
        return fitted

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "algorithm": None,
            "size": None,
            "maze_shape": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }
