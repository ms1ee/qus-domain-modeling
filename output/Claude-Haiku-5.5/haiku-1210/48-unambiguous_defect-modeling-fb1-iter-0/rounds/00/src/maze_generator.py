"""High-level maze generation and wall-removal facade."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.base import open_cells_connected, parse_point, prepare_maze
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import PATH, VALID_GENERATION_ALGORITHMS, WALL


class MazeGenerator:
    """Generates mazes with DFS or PRIM and post-processes them.

    Maze ``size`` is the number of cells per side; the produced matrix has
    shape ``(2*size+1, 2*size+1)``. The ``start_point`` input is a cell
    coordinate; returned ``start_point`` and ``end_point`` are matrix
    coordinates ([row, column]) consistent with the path finders.

    Attributes:
        seed: Default random seed (None for non-deterministic output).
        removed_wall_count: Number of walls removed by the last call to remove_walls.
        wall_count: Requested wall-removal count of the last call to remove_walls.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.removed_wall_count = 0
        self.wall_count = 0

    def generate(
        self,
        algorithm: str,
        size: int,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Number of cells per side (positive integer).
            start_point: Starting cell [row, column]; defaults to [0, 0].
            seed: Optional random seed overriding the instance seed.

        Returns:
            Dictionary with keys maze_matrix, start_point, end_point,
            generation_time, success, algorithm, size and error. On failure
            success is False, maze_matrix is None and error describes the problem.
        """
        result: Dict[str, Any] = {
            "success": False,
            "algorithm": algorithm,
            "size": size,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        seed_value = self.seed if seed is None else seed
        try:
            alg = self._normalize_algorithm(algorithm)
            cells = self._validate_size(size)
            start_cell = self._resolve_start(start_point, cells)
            t0 = time.perf_counter()
            if alg == "dfs":
                matrix = DFSGenerator(cells, seed=seed_value).generate(start_cell)
            else:
                matrix = PrimGenerator(cells, seed=seed_value).generate(start_cell)
            elapsed = time.perf_counter() - t0
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
            return result

        end_cell = (cells - 1, cells - 1)
        if start_cell == end_cell:
            end_cell = (0, 0)
        result.update(
            {
                "success": True,
                "algorithm": alg,
                "maze_matrix": matrix,
                "start_point": [2 * start_cell[0] + 1, 2 * start_cell[1] + 1],
                "end_point": [2 * end_cell[0] + 1, 2 * end_cell[1] + 1],
                "generation_time": elapsed,
                "size": cells,
            }
        )
        return result

    def remove_walls(
        self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None
    ) -> np.ndarray:
        """Randomly remove interior walls while keeping open cells connected.

        Only walls that separate two open cells are candidates, so the outer
        border is never opened. Each removal is verified for connectivity and
        reverted if it would break it.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Maximum number of walls to remove (non-negative int).
            seed: Optional random seed.

        Returns:
            Optimized maze matrix (uint8).

        Raises:
            ValueError: If the matrix or wall_count is invalid.
        """
        grid = prepare_maze(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = grid.copy()
        candidates = self._find_removable_walls(result)
        rng = random.Random(seed if seed is not None else self.seed)
        rng.shuffle(candidates)
        original_connected = open_cells_connected(grid)

        removed = 0
        for node in candidates:
            if removed >= wall_count:
                break
            result[node] = PATH
            if original_connected and not open_cells_connected(result):
                result[node] = WALL
                continue
            removed += 1

        self.wall_count = int(wall_count)
        self.removed_wall_count = removed
        return result

    @staticmethod
    def _find_removable_walls(grid: np.ndarray):
        """Return interior wall cells lying between two open cells."""
        rows, cols = grid.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if grid[r, c] != WALL:
                    continue
                vertical = grid[r - 1, c] == PATH and grid[r + 1, c] == PATH
                horizontal = grid[r, c - 1] == PATH and grid[r, c + 1] == PATH
                if vertical or horizontal:
                    candidates.append((r, c))
        return candidates

    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise ValueError("algorithm must be a string: 'dfs' or 'prim'")
        alg = algorithm.lower()
        if alg not in VALID_GENERATION_ALGORITHMS:
            raise ValueError(
                f"unknown generation algorithm {algorithm!r}; expected 'dfs' or 'prim'"
            )
        return alg

    @staticmethod
    def _validate_size(size: Any) -> int:
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise ValueError(f"maze size must be an integer, got {size!r}")
        if size < 1:
            raise ValueError(f"maze size must be a positive integer, got {size}")
        return int(size)

    @staticmethod
    def _resolve_start(start_point: Any, cells: int):
        if start_point is None:
            return (0, 0)
        node = parse_point(start_point, "start_point")
        if not (0 <= node[0] < cells and 0 <= node[1] < cells):
            raise ValueError(
                f"start_point {list(node)} is out of bounds for a maze with {cells} cells per side"
            )
        return node
