"""Maze generation facade and wall-removal post-processing."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.dfs_generator import DFS_DEFAULT_START, DFS_OFFSET, DFSGenerator
from algorithms.grid_utils import (
    bfs_distances,
    coord_to_list,
    farthest_point,
    prepare_matrix,
)
from algorithms.maze_grid import resolve_start, validate_size
from algorithms.prim_generator import PRIM_DEFAULT_START, PRIM_OFFSET, PrimGenerator

GENERATORS = {
    "dfs": {"cls": DFSGenerator, "offset": DFS_OFFSET, "default_start": DFS_DEFAULT_START},
    "prim": {"cls": PrimGenerator, "offset": PRIM_OFFSET, "default_start": PRIM_DEFAULT_START},
}


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls for extra loops."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.last_generation_time: float = 0.0
        self.last_removed_count: int = 0

    def generate(self, algorithm: Any, size: Any, start_point: Any = None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys success, algorithm, maze_matrix, start_point,
        end_point, generation_time and error. Errors are reported in the
        result instead of raised.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        try:
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported algorithm {algorithm!r}; choose 'dfs' or 'prim'"
                )
            size = validate_size(size)
            spec = GENERATORS[name]
            if seed is not None:
                self.rng = random.Random(seed)
            start = resolve_start(size, spec["offset"], start_point, spec["default_start"])
            generator = spec["cls"](self.rng)
            began = time.perf_counter()
            matrix = generator.generate(size, start)
            elapsed = time.perf_counter() - began
            end = farthest_point(matrix, start)
        except ValueError as exc:
            return {
                "success": False,
                "algorithm": name,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "error": str(exc),
            }
        self.last_generation_time = elapsed
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": matrix,
            "start_point": coord_to_list(start),
            "end_point": coord_to_list(end),
            "generation_time": float(elapsed),
            "error": None,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: Any) -> np.ndarray:
        """Remove about wall_count walls lying between two adjacent path cells.

        A candidate wall is a wall pixel whose two opposite neighbours (left
        and right, or top and bottom) are both paths. Converting such a
        wall to a path never disconnects the maze; connectivity is verified
        after removal. Raises ValueError for invalid input.
        """
        matrix = prepare_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = matrix.shape
        candidates: List[Tuple[int, int]] = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if matrix[r, c] != 1:
                    continue
                horizontal = matrix[r, c - 1] == 0 and matrix[r, c + 1] == 0
                vertical = matrix[r - 1, c] == 0 and matrix[r + 1, c] == 0
                if horizontal or vertical:
                    candidates.append((r, c))

        result = matrix.copy()
        open_cells = np.argwhere(matrix == 0)
        if open_cells.size == 0:
            self.last_removed_count = 0
            return result
        origin = (int(open_cells[0][0]), int(open_cells[0][1]))
        reachable_before = len(bfs_distances(matrix, origin))

        count = min(int(wall_count), len(candidates))
        chosen = self.rng.sample(candidates, count) if count > 0 else []
        for r, c in chosen:
            result[r, c] = 0

        reachable_after = len(bfs_distances(result, origin))
        if reachable_after < reachable_before:
            # Should not happen (removals only add openings); keep the original.
            self.last_removed_count = 0
            return matrix.copy()
        self.last_removed_count = count
        return result
