"""Maze generation facade with optional wall removal post-processing."""

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import (
    OPEN_VALUE,
    WALL_VALUE,
    check_maze_matrix,
    connected_component,
    normalize_point,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generates mazes with the DFS or PRIM algorithm.

    Maze matrices use 0 for open passages and 1 for walls. Cells are located
    at even matrix indices, so the matrix shape is always odd. ``size`` is the
    matrix size per dimension (an int or a (rows, cols) pair); even values are
    reduced by one so that the matrix shape is odd.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")
    MIN_SIZE = 3

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm: str, size: Any, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) maze dimensions.
            start_point: [row, column] starting point; defaults to [0, 0].
                Odd coordinates are snapped down to the nearest cell.

        Returns a dictionary with keys: success, error, algorithm,
        maze_matrix (numpy.ndarray uint8), start_point, end_point,
        generation_time (float seconds), size (rows, cols).
        """
        try:
            key = self._normalize_algorithm(algorithm)
            rows, cols = self._normalize_size(size)
            raw_start = [0, 0] if start_point is None else normalize_point(start_point, "start_point")
            if not (0 <= raw_start[0] < rows and 0 <= raw_start[1] < cols):
                raise ValueError(
                    f"start_point {list(raw_start)} is out of bounds for maze size ({rows}, {cols})."
                )
            start = (raw_start[0] - raw_start[0] % 2, raw_start[1] - raw_start[1] % 2)
            end = (rows - 1, cols - 1)
            if end == start:
                end = (0, 0)

            generator_cls = DFSGenerator if key == "dfs" else PrimGenerator
            generator = generator_cls(rng=self.rng)

            began = time.perf_counter()
            maze = generator.generate(rows, cols, start)
            elapsed = time.perf_counter() - began

            maze_matrix = np.array(maze, dtype=np.uint8, copy=True)
            return {
                "success": True,
                "error": None,
                "algorithm": key,
                "maze_matrix": maze_matrix,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "generation_time": elapsed,
                "size": (rows, cols),
            }
        except (TypeError, ValueError) as exc:
            return self._error(algorithm, str(exc))
        except Exception as exc:  # pragma: no cover - defensive guard
            return self._error(algorithm, f"Unexpected error during generation: {exc}")

    def remove_walls(self, maze_matrix: np.ndarray, wall_count: int) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls.

        A wall is removed only if the maze's open cells stay connected, so
        the result remains a single connected maze. The number of walls
        actually removed is stored in ``last_removed_count``.

        Raises:
            ValueError: invalid matrix or wall_count.
            RuntimeError: wall_count > 0 but no wall could be removed safely.
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            raise ValueError(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}.")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}.")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze == WALL_VALUE))

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == WALL_VALUE
        ]
        self.rng.shuffle(candidates)

        removed = 0
        for position in candidates:
            if removed >= wall_count:
                break
            maze[position] = OPEN_VALUE
            if self._is_connected(maze):
                removed += 1
            else:
                maze[position] = WALL_VALUE

        walls_after = int(np.count_nonzero(maze == WALL_VALUE))
        if walls_before - walls_after != removed:
            raise RuntimeError("Wall removal verification failed: wall count mismatch.")
        self.last_removed_count = removed
        if wall_count > 0 and removed == 0:
            raise RuntimeError("No wall could be removed without breaking maze connectivity.")
        return maze

    @staticmethod
    def _is_connected(maze: np.ndarray) -> bool:
        open_cells = np.argwhere(maze == OPEN_VALUE)
        if len(open_cells) == 0:
            return False
        first = (int(open_cells[0][0]), int(open_cells[0][1]))
        return len(connected_component(maze, first)) == len(open_cells)

    @classmethod
    def _normalize_algorithm(cls, algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise TypeError(f"Algorithm name must be a string, got {type(algorithm).__name__}.")
        key = algorithm.strip().lower()
        if key not in cls.SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"Unknown generation algorithm '{algorithm}'. "
                f"Supported: {', '.join(cls.SUPPORTED_ALGORITHMS)}."
            )
        return key

    @classmethod
    def _normalize_size(cls, size: Any) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise TypeError("Maze size must be an int or a (rows, cols) pair, not bool.")
        if isinstance(size, (int, np.integer)):
            dims = [int(size), int(size)]
        elif isinstance(size, (tuple, list)) and len(size) == 2 and all(
            isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size
        ):
            dims = [int(size[0]), int(size[1])]
        else:
            raise TypeError(f"Maze size must be an int or a (rows, cols) pair, got {size!r}.")

        adjusted = []
        for dim in dims:
            if dim < 0:
                raise ValueError(f"Maze size must not be negative, got {dim}.")
            if dim < cls.MIN_SIZE:
                raise ValueError(f"Maze size must be at least {cls.MIN_SIZE}, got {dim}.")
            adjusted.append(dim if dim % 2 == 1 else dim - 1)
        return adjusted[0], adjusted[1]

    @staticmethod
    def _error(algorithm: Any, message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
