"""Maze generation (DFS / Prim), wall removal and maze post-processing."""

import random
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import DEFAULT_START_POINT, GENERATION_ALGORITHMS, MIN_MAZE_SIZE, PATH, WALL, normalize_algorithm
from core_utils import bfs_distances, check_maze_matrix, count_regions, in_bounds, to_coordinate


def _normalize_algorithm(algorithm: Any) -> str:
    name = normalize_algorithm(algorithm)
    if name is None or name not in GENERATION_ALGORITHMS:
        raise ValueError(f"unsupported generation algorithm '{algorithm}', choose from {GENERATION_ALGORITHMS}")
    return name


def _normalize_size(size: Any) -> Tuple[int, int]:
    """Return the requested (rows, cols) of the maze; must be at least MIN_MAZE_SIZE."""
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("maze size pair must contain exactly two values [rows, cols]")
        dims = list(size)
    else:
        dims = [size, size]
    result = []
    for dim in dims:
        if isinstance(dim, bool) or not isinstance(dim, (int, np.integer)):
            raise TypeError(f"maze size must be an integer or a pair of integers, got {size!r}")
        dim = int(dim)
        if dim < 0:
            raise ValueError(f"negative maze size: {dim}")
        if dim < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {dim}")
        result.append(dim)
    return result[0], result[1]


def _snap_to_cell(point: Tuple[int, int], rows: int, cols: int) -> Tuple[int, int]:
    """Move a grid point onto a maze cell (odd row and odd column) inside the odd-sized grid."""
    def snap(v: int, limit: int) -> int:
        v = min(max(v, 0), limit - 1)
        if v % 2 == 1:
            return v
        if v + 1 <= limit - 2:
            return v + 1
        return v - 1

    return snap(point[0], rows), snap(point[1], cols)


class MazeGenerator:
    """Generates perfect mazes and performs wall removal post-processing."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.last_removed_walls = 0

    def generate(self, algorithm: str, size: Any, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        algorithm: "dfs" or "prim".
        size: int or [rows, cols]. The returned maze has exactly this shape. Even
              dimensions are generated on an odd-sized cell grid and padded with a wall
              row/column.
        start_point: [row, col] starting point, default [0, 0]. Points on walls are
                     moved to the nearest maze cell; the snapped point is returned.

        Returns dict with keys: success, maze_matrix (uint8, 0 = path, 1 = wall),
        start_point, end_point ([row, col] lists), generation_time (seconds),
        statistics, shape, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
            "shape": None,
            "error": None,
        }
        try:
            algo = _normalize_algorithm(algorithm)
            req_rows, req_cols = _normalize_size(size)
            requested = to_coordinate(
                list(DEFAULT_START_POINT) if start_point is None else start_point, "start_point"
            )
            if not in_bounds(np.zeros((req_rows, req_cols), dtype=np.uint8), requested):
                raise ValueError(
                    f"start_point {list(requested)} is out of bounds for maze shape {(req_rows, req_cols)}"
                )
            rows = req_rows - 1 if req_rows % 2 == 0 else req_rows
            cols = req_cols - 1 if req_cols % 2 == 0 else req_cols
            start_cell = _snap_to_cell(requested, rows, cols)

            if algo == "dfs":
                gen = generate_dfs(rows, cols, start_cell, self._rng)
            else:
                gen = generate_prim(rows, cols, start_cell, self._rng)

            maze = np.full((req_rows, req_cols), WALL, dtype=np.uint8)
            maze[:rows, :cols] = gen["maze_map"]
            distances = bfs_distances(maze, start_cell)
            end_cell = max(distances, key=distances.get)

            result.update({
                "success": True,
                "maze_matrix": maze,
                "start_point": [start_cell[0], start_cell[1]],
                "end_point": [end_cell[0], end_cell[1]],
                "generation_time": gen["generation_time"],
                "statistics": {
                    "generation_time": gen["generation_time"],
                    "memory_steps": len(gen["memory"]),
                    "open_cells": int(np.sum(maze == PATH)),
                    "wall_cells": int(np.sum(maze == WALL)),
                },
                "shape": [req_rows, req_cols],
            })
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Remove up to wall_count interior walls that separate two open cells.

        Removing such walls creates loops and never disconnects the maze.
        Connectivity is verified before and after removal. Raises ValueError /
        TypeError for invalid input. Sets self.last_removed_walls to the number
        of walls actually removed.
        """
        maze = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        candidates: List[Tuple[int, int]] = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL and (
                    (maze[r - 1, c] == PATH and maze[r + 1, c] == PATH)
                    or (maze[r, c - 1] == PATH and maze[r, c + 1] == PATH)
                ):
                    candidates.append((r, c))

        was_connected = count_regions(maze) <= 1
        self._rng.shuffle(candidates)
        new_maze = maze.copy()
        for r, c in candidates[: int(wall_count)]:
            new_maze[r, c] = PATH

        walls_before = int(np.sum(maze == WALL))
        walls_after = int(np.sum(new_maze == WALL))
        removed = walls_before - walls_after

        if was_connected and count_regions(new_maze) > 1:
            # Safety net: never return a maze that became disconnected.
            self.last_removed_walls = 0
            return maze.copy()

        if removed != min(int(wall_count), len(candidates)):
            raise RuntimeError("wall removal verification failed")
        self.last_removed_walls = removed
        return new_maze
