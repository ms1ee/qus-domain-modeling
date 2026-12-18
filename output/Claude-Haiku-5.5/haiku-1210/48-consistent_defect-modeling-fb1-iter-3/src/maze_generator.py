"""Unified maze generation interface and wall-removal post-processing."""

from __future__ import annotations

import random
import warnings
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    Point,
    check_maze_array,
    open_neighbors,
    validate_maze_values,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


def _count_open_components(maze: np.ndarray) -> int:
    """Count connected components of passable cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH_VALUE and not seen[row, col]:
                count += 1
                seen[row, col] = True
                stack: List[Point] = [(row, col)]
                while stack:
                    node = stack.pop()
                    for neighbour in open_neighbors(maze, node):
                        if not seen[neighbour[0], neighbour[1]]:
                            seen[neighbour[0], neighbour[1]] = True
                            stack.append(neighbour)
    return count


class WallRemover:
    """Randomly open interior walls that separate two passable cells."""

    def __init__(self, wall_count: int = 0, seed: Optional[int] = None) -> None:
        self.wall_count = wall_count
        self.rng = random.Random(seed)

    def remove(self, maze_matrix, wall_count: Optional[int] = None) -> np.ndarray:
        """Return a new matrix with up to wall_count eligible walls removed.

        Invalid input never crashes: a warning with the error description is
        emitted and a safe array is returned (a copy of an ndarray input, or an
        empty uint8 matrix otherwise).
        """
        count = self.wall_count if wall_count is None else wall_count
        if isinstance(count, bool) or not isinstance(count, (int, np.integer)) or count < 0:
            return self._fallback(maze_matrix, "wall_count must be a non-negative integer")
        error = check_maze_array(maze_matrix) or validate_maze_values(maze_matrix)
        if error is not None:
            return self._fallback(maze_matrix, error)

        original = maze_matrix.copy()
        if count == 0:
            return original

        rows, cols = original.shape
        candidates: List[Tuple[int, int]] = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if original[row, col] != WALL_VALUE:
                    continue
                horizontal = original[row, col - 1] == PATH_VALUE and original[row, col + 1] == PATH_VALUE
                vertical = original[row - 1, col] == PATH_VALUE and original[row + 1, col] == PATH_VALUE
                if horizontal or vertical:
                    candidates.append((row, col))

        k = min(int(count), len(candidates))
        chosen = self.rng.sample(candidates, k) if k > 0 else []
        result = original.copy()
        for row, col in chosen:
            result[row, col] = PATH_VALUE

        # Opening walls can only merge regions; verify this did not break connectivity.
        if _count_open_components(result) > _count_open_components(original):
            return original
        return result

    @staticmethod
    def _fallback(maze_matrix, message: str) -> np.ndarray:
        warnings.warn(f"remove_walls: {message}", RuntimeWarning, stacklevel=3)
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix.copy()
        return np.zeros((0, 0), dtype=np.uint8)


def _failure(message: str) -> dict:
    return {
        "success": False,
        "error": message,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


class MazeGenerator:
    """Facade for DFS and PRIM maze generation plus wall removal."""

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None, config: Optional[Config] = None) -> None:
        self.config = config or Config()
        self.dfs = DFSGenerator(seed)
        self.prim = PrimGenerator(seed)
        self.wall_remover = WallRemover(seed=seed)

    def generate(self, algorithm, size=None, start_point=None) -> dict:
        """Generate a maze.

        algorithm: "dfs" or "prim".
        size: matrix side length (defaults to config.default_size).
        start_point: [row, col] start (defaults per algorithm).

        Returns a dict with success, error, maze_matrix, start_point,
        end_point and generation_time.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if key not in self.ALGORITHMS:
            return _failure(f"Unsupported algorithm {algorithm!r}; choose 'dfs' or 'prim'")
        size = self.config.default_size if size is None else size
        if start_point is None:
            start_point = (
                self.config.default_dfs_start_point
                if key == "dfs"
                else self.config.default_prim_start_point
            )
        try:
            if key == "dfs":
                raw = self.dfs.generate(size, start_point)
            else:
                raw = self.prim.generate(size, start_point)
        except (ValueError, TypeError) as exc:
            return _failure(str(exc))
        raw.update({"success": True, "error": None, "algorithm": key})
        return raw

    def remove_walls(self, maze_matrix, wall_count: int) -> np.ndarray:
        """Remove wall_count walls that separate two path cells.

        Returns the optimized maze matrix (a new array). Invalid input yields a
        warning and a safe fallback array instead of an exception.
        """
        return self.wall_remover.remove(maze_matrix, wall_count)
