"""Maze generation and wall-removal facade."""

import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import count_open_regions, to_matrix, to_point
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, GENERATION_ALGORITHMS, PATH, WALL


class MazeGenerator:
    """Generates perfect mazes and post-processes them by removing walls.

    Coordinate convention: ``size`` is the number of cells (rows, cols). The
    returned maze matrix has shape ``(2*rows+1, 2*cols+1)``. ``start_point``
    is given in cell coordinates; returned start/end points are matrix
    coordinates ``[row, column]``.
    """

    def __init__(self) -> None:
        self._generators = {
            "dfs": generate_dfs_maze,
            "prim": generate_prim_maze,
        }
        self.last_removed_count = 0

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols) pair of cell counts.
            start_point: starting cell [row, col]; defaults to [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with success (bool), error (str or None), maze_matrix (uint8 ndarray),
            start_point ([row, col] matrix coordinates), end_point ([row, col]),
            generation_time (seconds), algorithm, size, cell_grid_size.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else algorithm
        if name not in self._generators:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; "
                f"expected one of {', '.join(GENERATION_ALGORITHMS)}",
                algorithm,
            )
        try:
            rows, cols = self._parse_size(size)
            start_cell = self._parse_start(start_point, rows, cols)
            rng = np.random.default_rng(seed)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), algorithm)

        t0 = time.perf_counter()
        maze = self._generators[name](rows, cols, start_cell, rng)
        elapsed = time.perf_counter() - t0

        sr, sc = start_cell
        end_cell = (rows - 1, cols - 1)
        if end_cell == start_cell and rows * cols > 1:
            end_cell = (0, 0)
        start_matrix = [2 * sr + 1, 2 * sc + 1]
        end_matrix = [2 * end_cell[0] + 1, 2 * end_cell[1] + 1]

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "size": (rows, cols),
            "cell_grid_size": (rows, cols),
            "maze_matrix": maze,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": float(elapsed),
        }

    def remove_walls(
        self,
        maze_matrix: Any,
        wall_count: int,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Randomly open interior walls and verify the result.

        Outer boundary walls are never removed. Opening a wall cannot split an
        open region, so connectivity is verified after removal. The number of
        removed walls is stored in ``self.last_removed_count``.

        Raises:
            TypeError: if wall_count is not an integer.
            ValueError: for invalid matrices, negative wall_count or when no wall can be removed.
            RuntimeError: if the post-removal verification fails.
        """
        maze = to_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        original_walls = int(np.count_nonzero(maze == WALL))
        original_regions = count_open_regions(maze)

        inner = maze[1:-1, 1:-1]
        candidates = np.argwhere(inner == WALL) + 1
        rng = np.random.default_rng(seed)
        order = rng.permutation(len(candidates))
        take = min(int(wall_count), len(candidates))
        chosen = candidates[order[:take]]

        result = maze.copy()
        if len(chosen) > 0:
            result[chosen[:, 0], chosen[:, 1]] = PATH

        remaining_walls = int(np.count_nonzero(result == WALL))
        removed = original_walls - remaining_walls
        if wall_count > 0 and removed == 0:
            raise ValueError("no removable interior walls found in the maze")
        if removed != len(chosen):
            raise RuntimeError(
                f"wall removal verification failed: expected {len(chosen)} removed, got {removed}"
            )
        if original_regions == 1 and count_open_regions(result) != 1:
            raise RuntimeError("connectivity was broken during wall removal")

        self.last_removed_count = removed
        return result

    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise TypeError("size must be an integer or a (rows, cols) pair")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif (
            isinstance(size, (list, tuple))
            and len(size) == 2
            and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size)
        ):
            rows, cols = int(size[0]), int(size[1])
        else:
            raise TypeError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
        if rows < 0 or cols < 0:
            raise ValueError(f"maze size must not be negative, got {size!r}")
        if rows == 0 or cols == 0:
            raise ValueError(f"maze size must be at least 1, got {size!r}")
        return rows, cols

    @staticmethod
    def _parse_start(start_point: Any, rows: int, cols: int) -> Tuple[int, int]:
        if start_point is None:
            start_point = DEFAULT_START_POINT
        point = to_point(start_point, "start_point")
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"start_point {list(point)} is out of bounds for a {rows}x{cols} cell grid"
            )
        return point

    @staticmethod
    def _failure(message: str, algorithm: Any) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "size": None,
            "cell_grid_size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
