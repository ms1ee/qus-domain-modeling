"""Maze generation facade with post-processing (wall removal)."""
from __future__ import annotations

from time import perf_counter
from typing import Dict, Optional, Tuple

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_maze_matrix,
    count_components,
    normalize_size,
    open_grid,
    parse_coordinate,
    snap_to_cell,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generates mazes with DFS or PRIM and optionally removes walls.

    Attributes:
        size: (rows, cols) of the last generated maze.
        start_point: [row, col] start of the last generated maze.
        last_removed_count: number of walls removed by the last remove_walls call.
    """

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.size: Optional[Tuple[int, int]] = None
        self.start_point: Optional[list] = None
        self.last_removed_count = 0

    def generate(self, algorithm: str, size, start_point=None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols); each dimension must be >= 3.
            start_point: [row, col] starting position (default [0, 0]). It is
                snapped to the nearest cell position inside the maze.

        Returns:
            dict with keys success, maze_matrix, start_point, end_point,
            generation_time, algorithm, requested_start_point, error.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "requested_start_point": None,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in self.ALGORITHMS:
                raise ValueError(
                    f"unknown generation algorithm {algorithm!r}; choose one of {self.ALGORITHMS}"
                )
            algo = algorithm.lower()
            result["algorithm"] = algo
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = [0, 0]
            r, c = parse_coordinate(start_point, "start_point", (rows, cols))
            result["requested_start_point"] = [r, c]
            sr, sc = snap_to_cell(r, rows), snap_to_cell(c, cols)

            if algo == "dfs":
                generator = DFSGenerator(rng=self.rng)
            else:
                generator = PrimGenerator(rng=self.rng)

            t0 = perf_counter()
            maze = generator.generate(rows, cols, (sr, sc))
            elapsed = perf_counter() - t0

            maze = np.asarray(maze, dtype=np.uint8)
            grid = open_grid(maze)
            end = self._farthest_open_cell(grid, (sr, sc))

            self.size = (rows, cols)
            self.start_point = [sr, sc]
            result.update(
                success=True,
                maze_matrix=maze,
                start_point=[sr, sc],
                end_point=[end[0], end[1]],
                generation_time=float(elapsed),
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # keep the program from crashing
            result["error"] = f"unexpected error during maze generation: {exc}"
        return result

    def remove_walls(self, maze_matrix, wall_count: int) -> np.ndarray:
        """Remove up to wall_count interior walls while keeping the maze connected.

        Only walls that separate two open cells on opposite sides are candidates.
        Each removal is verified: the number of connected open regions must not grow.

        Returns:
            A new uint8 maze matrix. The number of removed walls is stored in
            self.last_removed_count.

        Raises:
            ValueError: for invalid wall_count or invalid maze matrices.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")
        arr = check_maze_matrix(maze_matrix)
        if not np.isin(arr, [0, 1]).all():
            raise ValueError("maze matrix must contain only 0 (path) and 1 (wall) values")

        maze = arr.astype(np.uint8).copy()
        rows, cols = maze.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == 1 and (
                    (maze[r - 1, c] == 0 and maze[r + 1, c] == 0)
                    or (maze[r, c - 1] == 0 and maze[r, c + 1] == 0)
                ):
                    candidates.append((r, c))

        removed = 0
        current_components = count_components(open_grid(maze))
        if candidates and wall_count > 0:
            order = self.rng.permutation(len(candidates))
            for idx in order:
                if removed >= wall_count:
                    break
                r, c = candidates[int(idx)]
                maze[r, c] = 0
                new_components = count_components(open_grid(maze))
                if new_components <= current_components:
                    removed += 1
                    current_components = new_components
                else:
                    maze[r, c] = 1

        self.last_removed_count = removed
        return maze

    @staticmethod
    def _farthest_open_cell(grid, source) -> Tuple[int, int]:
        """Return the open cell with the greatest BFS distance from source."""
        distances = bfs_distances(grid, source)
        return max(distances, key=distances.get)
