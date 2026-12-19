"""Maze generation and post-processing (wall removal)."""

import time

import numpy as np

from algorithms.common import (
    MazeError,
    coerce_maze,
    count_components,
    farthest_open_cell,
    normalize_size,
    open_neighbors,
    parse_point,
    snap_to_cell,
)
from algorithms.dfs_generator import dfs_generate
from algorithms.prim_generator import prim_generate
from config import DEFAULT_START_POINT, GENERATION_ALGORITHMS, PATH, WALL


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls for post-processing."""

    def __init__(self, seed=None):
        """Create a generator.

        Args:
            seed: optional integer seed for reproducible random choices.
        """
        self._rng = np.random.default_rng(seed)
        self.last_walls_removed = 0

    def generate(self, algorithm, size, start_point=DEFAULT_START_POINT, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols). Even values are increased by one.
            start_point: [row, col] start; snapped to the nearest passage cell.
            seed: optional seed for this generation call.

        Returns:
            dict with keys: success, algorithm, maze_matrix (uint8 ndarray or None),
            start_point ([row, col]), end_point ([row, col]), generation_time (s),
            shape, error.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": None,
            "shape": None,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in GENERATION_ALGORITHMS:
                raise MazeError(
                    f"unknown generation algorithm {algorithm!r}; "
                    f"expected one of {GENERATION_ALGORITHMS}"
                )
            key = algorithm.lower()
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = DEFAULT_START_POINT
            raw_start = parse_point(start_point, "start_point")
            start = snap_to_cell(raw_start, rows, cols)

            rng = np.random.default_rng(seed) if seed is not None else self._rng
            t0 = time.perf_counter()
            if key == "dfs":
                maze, _state = dfs_generate(rows, cols, start, rng)
            else:
                maze, _state = prim_generate(rows, cols, start, rng)
            elapsed = time.perf_counter() - t0

            end = farthest_open_cell(maze, start)
            result.update(
                success=True,
                algorithm=key,
                maze_matrix=maze,
                start_point=[int(start[0]), int(start[1])],
                end_point=[int(end[0]), int(end[1])],
                generation_time=float(elapsed),
                shape=[rows, cols],
            )
        except MazeError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"unexpected generation error: {exc}"
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls to create loops and shortcuts.

        Only walls with at least two open orthogonal neighbours are candidates,
        so removing them never disconnects the maze. Connectivity is verified
        after removal and the number of removed walls is verified against the
        wall count before and after.

        Args:
            maze_matrix: original maze matrix (0 path, 1 wall).
            wall_count: number of walls to try to remove (non-negative int).

        Returns:
            numpy.ndarray (uint8) with the optimized maze. The number of walls
            actually removed is stored in self.last_walls_removed.

        Raises:
            ValueError: for invalid maze or wall_count.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        try:
            maze = coerce_maze(maze_matrix).copy()
        except MazeError as exc:
            raise ValueError(str(exc)) from exc

        rows, cols = maze.shape
        components_before = count_components(maze)
        walls_before = int(np.count_nonzero(maze == WALL))

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL:
                    candidates.append((r, c))

        order = self._rng.permutation(len(candidates)) if candidates else []
        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = candidates[int(idx)]
            if len(open_neighbors(maze, r, c)) >= 2:
                maze[r, c] = PATH
                removed += 1

        components_after = count_components(maze)
        walls_after = int(np.count_nonzero(maze == WALL))
        if components_after > components_before:
            raise ValueError("wall removal disconnected the maze; aborting")
        if walls_before - walls_after != removed:
            raise ValueError("wall removal verification failed")

        self.last_walls_removed = removed
        return maze
