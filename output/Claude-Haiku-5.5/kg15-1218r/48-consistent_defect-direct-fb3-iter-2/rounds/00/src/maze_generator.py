"""Maze generation facade: DFS/PRIM generation and wall removal."""

import random
import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DFS_DEFAULT_START,
    MAX_MAZE_DIMENSION,
    PATH,
    PRIM_DEFAULT_START,
    SUPPORTED_GENERATORS,
    WALL,
)
from utils.grid_utils import count_components, parse_coordinate, parse_int, to_list


def find_removable_walls(maze):
    """Return wall cells that sit between two passable cells (horizontally or vertically)."""
    rows, cols = maze.shape
    candidates = []
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] != WALL:
                continue
            horizontal = 0 < c < cols - 1 and maze[r, c - 1] == PATH and maze[r, c + 1] == PATH
            vertical = 0 < r < rows - 1 and maze[r - 1, c] == PATH and maze[r + 1, c] == PATH
            if horizontal or vertical:
                candidates.append((r, c))
    return candidates


class MazeGenerator:
    """Generate mazes and post-process them."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or [rows, cols].
            start_point: [row, col]; defaults to [0, 0] for DFS and [1, 1] for PRIM.

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, generation_time (seconds), generation_time_ms, error.
        """
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "generation_time_ms": 0.0,
            "error": None,
        }
        try:
            name = self._normalize_algorithm(algorithm)
            rows, cols = self._parse_size(size)
            default = DFS_DEFAULT_START if name == "dfs" else PRIM_DEFAULT_START
            start = parse_coordinate(default if start_point is None else start_point, "start_point")
            if not (0 <= start[0] < rows and 0 <= start[1] < cols):
                raise ValueError(
                    f"start point {list(start)} is out of bounds for maze size {rows}x{cols}"
                )

            began = time.perf_counter()
            if name == "dfs":
                maze, start_out, end_out = generate_dfs_maze(rows, cols, start, self._rng)
            else:
                maze, start_out, end_out = generate_prim_maze(rows, cols, start, self._rng)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update(
            success=True,
            algorithm=name,
            maze_matrix=maze,
            start_point=to_list(start_out),
            end_point=to_list(end_out),
            generation_time=elapsed,
            generation_time_ms=elapsed * 1000.0,
        )
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove up to wall_count walls that lie between two passable cells.

        Removing such walls only adds passages, so connectivity is preserved;
        the component count is still verified and the original returned if it
        ever increased.

        Returns:
            Optimized maze matrix (same dtype and shape as the input).

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise TypeError(f"maze_matrix must be numpy.ndarray, got {type(maze_matrix).__name__}")
        if maze_matrix.ndim != 2 or maze_matrix.size == 0:
            raise ValueError("maze_matrix must be a non-empty 2-D matrix")
        if not np.issubdtype(maze_matrix.dtype, np.integer):
            raise TypeError(f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
        if not np.isin(maze_matrix, (PATH, WALL)).all():
            raise ValueError("maze_matrix may contain only 0 (path) and 1 (wall)")
        count = parse_int(wall_count, "wall_count")
        if count < 0:
            raise ValueError(f"wall_count must be non-negative, got {count}")

        optimized = maze_matrix.copy()
        candidates = find_removable_walls(optimized)
        before = count_components(optimized)
        chosen = self._rng.sample(candidates, min(count, len(candidates)))
        for r, c in chosen:
            optimized[r, c] = PATH

        if count_components(optimized) > before:
            return maze_matrix.copy()
        return optimized

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower()
        if name not in SUPPORTED_GENERATORS:
            raise ValueError(f"unsupported generator '{algorithm}'; choose from dfs, prim")
        return name

    @staticmethod
    def _parse_size(size):
        if isinstance(size, (list, tuple, np.ndarray)):
            if len(size) != 2:
                raise ValueError(f"size must be an int or [rows, cols], got {len(size)} elements")
            rows = parse_int(size[0], "rows")
            cols = parse_int(size[1], "cols")
        else:
            rows = cols = parse_int(size, "size")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got {rows}x{cols}")
        if rows > MAX_MAZE_DIMENSION or cols > MAX_MAZE_DIMENSION:
            raise ValueError(f"maze dimensions must not exceed {MAX_MAZE_DIMENSION}")
        return rows, cols
