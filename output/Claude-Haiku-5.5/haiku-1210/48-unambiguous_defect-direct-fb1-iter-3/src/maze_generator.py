"""Maze generation (DFS and PRIM) and post-processing (wall removal)."""

import numpy as np

from algorithms import dfs_generator, prim_generator
from config import (
    DEFAULT_START_POINT,
    GENERATION_ALGORITHMS,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    PATH_VALUE,
    WALL_VALUE,
)
from grid_utils import count_components, farthest_open_cell, neighbors, to_point
from maze_validator import MazeValidator


def _connect_point(maze, point):
    """Ensure the given [row, col] point is open and connected to the maze.

    If the point is a wall, it is opened and an L-shaped passage is carved to
    the nearest open cell. Opening walls never disconnects open cells.
    """
    row, col = point
    if maze[row, col] == PATH_VALUE:
        return
    opens = np.argwhere(maze == PATH_VALUE)
    if opens.size == 0:
        maze[row, col] = PATH_VALUE
        return
    distances = np.abs(opens[:, 0] - row) + np.abs(opens[:, 1] - col)
    target_row, target_col = (int(v) for v in opens[int(np.argmin(distances))])
    maze[row, col] = PATH_VALUE
    cur_row, cur_col = row, col
    while cur_row != target_row:
        cur_row += 1 if target_row > cur_row else -1
        maze[cur_row, cur_col] = PATH_VALUE
    while cur_col != target_col:
        cur_col += 1 if target_col > cur_col else -1
        maze[cur_row, cur_col] = PATH_VALUE


class MazeGenerator:
    """Generates mazes and removes walls from existing mazes."""

    def __init__(self):
        self._generators = {
            "dfs": dfs_generator.generate,
            "prim": prim_generator.generate,
        }
        self._validator = MazeValidator()
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None, wall_removal=0):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int, or [rows, cols].
            start_point: [row, column] start (default [0, 0]). The returned
                start_point is exactly the requested point, which is opened
                and connected to the maze if it was a wall.
            seed: optional random seed for reproducibility.
            wall_removal: number of interior walls to remove after generation.

        Returns a dict with keys: success, error, algorithm, maze_matrix,
        start_point, end_point, generation_time, statistics.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        try:
            if name not in self._generators:
                raise ValueError(
                    f"unsupported algorithm {algorithm!r}; choose from {GENERATION_ALGORITHMS}"
                )
            rows, cols = self._parse_size(size)
            if start_point is None:
                start_point = DEFAULT_START_POINT
            start = to_point(start_point, "start_point")
            if not (0 <= start[0] < rows and 0 <= start[1] < cols):
                raise ValueError(
                    f"start_point {list(start)} is out of bounds for maze size {rows}x{cols}"
                )
            if isinstance(wall_removal, bool) or not isinstance(wall_removal, (int, np.integer)):
                raise ValueError("wall_removal must be an integer")
            if wall_removal < 0:
                raise ValueError("wall_removal must be non-negative")

            rng = np.random.default_rng(seed)
            raw = self._generators[name](rows, cols, start, rng)
            maze = np.array(raw["maze_matrix"], dtype=np.uint8, copy=True)
            _connect_point(maze, start)
            if wall_removal > 0:
                maze = self.remove_walls(maze, int(wall_removal), seed=seed)

            end = farthest_open_cell(maze, start)
            open_cells = int(np.count_nonzero(maze == PATH_VALUE))
            return {
                "success": True,
                "error": None,
                "algorithm": name,
                "maze_matrix": maze,
                "start_point": [int(start[0]), int(start[1])],
                "end_point": [int(end[0]), int(end[1])],
                "generation_time": float(raw["generation_time"]),
                "statistics": {
                    "shape": [rows, cols],
                    "open_cells": open_cells,
                    "wall_cells": int(maze.size - open_cells),
                    "generation_time": float(raw["generation_time"]),
                    "walls_removed": self.last_removed_count,
                },
            }
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": name if name is not None else str(algorithm),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "statistics": {},
            }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove up to wall_count interior walls while keeping the maze connected.

        Only walls with at least two open orthogonal neighbours are candidates,
        because removing them creates alternative routes. If the maze is already
        a single connected region, every such removal keeps it connected, so no
        rescan is needed. Otherwise each removal is verified and undone if the
        number of connected regions would grow. The number of walls removed is
        stored in last_removed_count.

        Raises ValueError for invalid input.
        """
        maze, errors = self._validator.check_format(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = maze.copy()
        rows, cols = result.shape
        base_regions = count_components(result)

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == WALL_VALUE:
                    open_count = sum(1 for _ in neighbors(result, (row, col)))
                    if open_count >= 2:
                        candidates.append((row, col))

        rng = np.random.default_rng(seed)
        order = rng.permutation(len(candidates)) if candidates else []
        removed = 0
        for index in order:
            if removed >= wall_count:
                break
            row, col = candidates[int(index)]
            if result[row, col] != WALL_VALUE:
                continue
            result[row, col] = PATH_VALUE
            if base_regions > 1 and count_components(result) > base_regions:
                result[row, col] = WALL_VALUE
                continue
            removed += 1

        self.last_removed_count = removed
        return result

    @staticmethod
    def _parse_size(size):
        if isinstance(size, (bool, np.bool_)):
            raise ValueError("maze size must be an integer or [rows, cols]")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        else:
            try:
                items = list(size)
            except TypeError as exc:
                raise ValueError("maze size must be an integer or [rows, cols]") from exc
            if len(items) != 2:
                raise ValueError("maze size must contain exactly two values [rows, cols]")
            for item in items:
                if isinstance(item, (bool, np.bool_)) or not isinstance(item, (int, np.integer)):
                    raise ValueError("maze size values must be integers")
            rows, cols = int(items[0]), int(items[1])
        if rows < 0 or cols < 0:
            raise ValueError(f"negative maze size is not allowed: {rows}x{cols}")
        if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE} in each dimension")
        if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
            raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE} in each dimension")
        return rows, cols
