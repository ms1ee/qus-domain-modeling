"""Maze generation facade and wall-removal post-processing.

Matrix convention: 0 = path, 1 = wall. Cells live at odd (row, col) indices,
so a maze of shape (2*n+1, 2*m+1) contains n x m cells.
"""
from __future__ import annotations

import random
import time
from typing import Dict, Optional, Tuple, Type

import numpy as np

from algorithms.base import (
    bfs_distances,
    count_components,
    ensure_maze_array,
    parse_point,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator

GENERATORS: Dict[str, Type] = {"dfs": DFSGenerator, "prim": PrimGenerator}


class WallRemover:
    """Post-processing that opens a random number of interior walls.

    Only walls lying between two open cells (a passage between corridors) are
    eligible, and the outer border is never opened. Opening walls can never
    disconnect the maze, and this is verified after removal.
    """

    def __init__(self, wall_count: int, rng: Optional[random.Random] = None) -> None:
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        self.wall_count = int(wall_count)
        self.rng = rng if rng is not None else random.Random()
        self.removed_count = 0

    def apply(self, maze_matrix) -> np.ndarray:
        maze = ensure_maze_array(maze_matrix).copy()
        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze))
        components_before = count_components(maze)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == 1:
                    horizontal = maze[r, c - 1] == 0 and maze[r, c + 1] == 0
                    vertical = maze[r - 1, c] == 0 and maze[r + 1, c] == 0
                    if horizontal or vertical:
                        candidates.append((r, c))

        k = min(self.wall_count, len(candidates))
        for r, c in self.rng.sample(candidates, k):
            maze[r, c] = 0
        self.removed_count = k

        walls_after = int(np.count_nonzero(maze))
        if walls_after != walls_before - k:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_components(maze) > components_before:
            raise RuntimeError("wall removal verification failed: maze connectivity broken")
        return maze


class MazeGenerator:
    """Generates mazes with DFS or Prim and post-processes them."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.rng = random.Random(seed)

    @staticmethod
    def _normalize_size(size) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise ValueError(f"size must be an int or a (rows, cols) pair, got {size!r}")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif (
            isinstance(size, (tuple, list))
            and len(size) == 2
            and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size)
        ):
            rows, cols = int(size[0]), int(size[1])
        else:
            raise ValueError(f"size must be an int or a (rows, cols) pair, got {size!r}")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got {size!r}")
        if rows < 3 or cols < 3:
            raise ValueError("maze size must be at least 3 in each dimension")
        if rows % 2 == 0:
            rows -= 1  # mazes need odd dimensions for wall/cell layout
        if cols % 2 == 0:
            cols -= 1
        return rows, cols

    def generate(self, algorithm, size, start_point=None, seed: Optional[int] = None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols). Even dimensions are reduced by one.
            start_point: [row, col] in matrix coordinates (default [0, 0]).
            seed: optional random seed for reproducible output.

        Returns:
            dict with keys success, error, maze_matrix, start_point,
            end_point, generation_time (seconds), algorithm, size.
        """
        result: Dict[str, object] = {
            "success": False,
            "error": None,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; "
                    f"choose from {sorted(GENERATORS)}"
                )
            name = algorithm.lower()
            rows, cols = self._normalize_size(size)
            cell_rows, cell_cols = (rows - 1) // 2, (cols - 1) // 2
            requested = start_point if start_point is not None else [0, 0]
            start_matrix = parse_point(requested, "start_point", (rows, cols))
            start_cell = (
                min(start_matrix[0] // 2, cell_rows - 1),
                min(start_matrix[1] // 2, cell_cols - 1),
            )

            rng = random.Random(seed) if seed is not None else self.rng
            generator = GENERATORS[name](rng=rng)
            began = time.perf_counter()
            maze = generator.generate(cell_rows, cell_cols, start_cell)
            elapsed = time.perf_counter() - began

            start = (2 * start_cell[0] + 1, 2 * start_cell[1] + 1)
            dist = bfs_distances(maze, start)
            end_idx = np.unravel_index(int(np.argmax(dist)), dist.shape)

            result.update(
                {
                    "success": True,
                    "maze_matrix": maze,
                    "start_point": [int(start[0]), int(start[1])],
                    "end_point": [int(end_idx[0]), int(end_idx[1])],
                    "generation_time": elapsed,
                    "size": (rows, cols),
                }
            )
        except ValueError as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count: int) -> np.ndarray:
        """Open up to wall_count interior walls and return the optimized matrix.

        Raises:
            ValueError: for invalid matrices or wall_count values.
        """
        remover = WallRemover(wall_count, rng=self.rng)
        return remover.apply(maze_matrix)
