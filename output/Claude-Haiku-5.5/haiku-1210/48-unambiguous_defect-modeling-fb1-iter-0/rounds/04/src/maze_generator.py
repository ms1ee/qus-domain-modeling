"""High-level maze generation and wall-removal facade.

Conventions:
    * ``size`` is the side length of the returned square maze matrix
      (``maze_matrix.shape == (size, size)``). Odd sizes are used directly;
      even sizes get one extra wall row/column appended.
    * ``start_point`` and the returned ``start_point``/``end_point`` are
      matrix coordinates ([row, column]). The returned start equals the
      requested start; if that position is a wall, a minimal wall route is
      carved from it to the nearest open cell so the start is open and the
      maze stays fully connected. The bottom-right corner is also kept open
      so that [size-1, size-1] is always a valid endpoint.
"""

from __future__ import annotations

import random
import time
from collections import deque
from typing import Any, Dict, Optional

import numpy as np

from algorithms.base import open_cells_connected, parse_point, prepare_maze
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import PATH, VALID_GENERATION_ALGORITHMS, WALL

MIN_MAZE_SIZE = 3
_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class MazeGenerator:
    """Generates mazes with DFS or PRIM and post-processes them.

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
        """Generate a square maze of shape (size, size).

        Args:
            algorithm: "dfs" or "prim".
            size: Matrix side length (integer >= 3).
            start_point: Starting matrix coordinate [row, column]; defaults to [0, 0].
            seed: Optional random seed overriding the instance seed.

        Returns:
            Dictionary with keys maze_matrix (uint8), start_point, end_point,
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
            dim = self._validate_size(size)
            cells = (dim - 1) // 2
            start_cell, start_node = self._resolve_start(start_point, dim, cells)
            t0 = time.perf_counter()
            if alg == "dfs":
                base = DFSGenerator(cells, seed=seed_value).generate(start_cell)
            else:
                base = PrimGenerator(cells, seed=seed_value).generate(start_cell)
            elapsed = time.perf_counter() - t0
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
            return result

        matrix = np.full((dim, dim), WALL, dtype=np.uint8)
        matrix[: base.shape[0], : base.shape[1]] = base
        self._ensure_open(matrix, start_node)
        if dim % 2 == 0:
            self._ensure_open(matrix, (dim - 1, dim - 1))

        end_cell = (cells - 1, cells - 1)
        if start_cell == end_cell:
            end_cell = (0, 0)
        end_matrix = [2 * end_cell[0] + 1, 2 * end_cell[1] + 1]

        result.update(
            {
                "success": True,
                "algorithm": alg,
                "maze_matrix": matrix,
                "start_point": [start_node[0], start_node[1]],
                "end_point": end_matrix,
                "generation_time": elapsed,
                "size": dim,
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
    def _ensure_open(matrix: np.ndarray, start) -> None:
        """Make a cell open by carving the shortest wall route to an open cell."""
        if matrix[start] == PATH:
            return
        rows, cols = matrix.shape
        parents = {start: None}
        queue = deque([start])
        goal = None
        while queue and goal is None:
            node = queue.popleft()
            for dr, dc in _OFFSETS:
                nxt = (node[0] + dr, node[1] + dc)
                if not (0 <= nxt[0] < rows and 0 <= nxt[1] < cols) or nxt in parents:
                    continue
                parents[nxt] = node
                if matrix[nxt] == PATH:
                    goal = nxt
                    break
                queue.append(nxt)
        if goal is None:
            return
        cur = parents[goal]
        while cur is not None:
            matrix[cur] = PATH
            cur = parents[cur]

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
        if size < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze size must be an integer >= {MIN_MAZE_SIZE}, got {size}"
            )
        return int(size)

    @staticmethod
    def _resolve_start(start_point: Any, dim: int, cells: int):
        """Validate the requested start and return (cell index, matrix start node).

        The cell index is the generator start (nearest cell of the requested
        position); the matrix start node is the requested position itself.
        """
        if start_point is None:
            node = (0, 0)
        else:
            node = parse_point(start_point, "start_point")
        if not (0 <= node[0] < dim and 0 <= node[1] < dim):
            raise ValueError(
                f"start_point {list(node)} is out of bounds for a maze of size {dim}"
            )
        cell = (min(node[0] // 2, cells - 1), min(node[1] // 2, cells - 1))
        return cell, node
