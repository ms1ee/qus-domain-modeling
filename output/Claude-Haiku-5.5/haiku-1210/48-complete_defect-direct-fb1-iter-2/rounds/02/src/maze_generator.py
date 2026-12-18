"""High-level maze generation facade and wall removal post-processing."""

import time
from typing import Any, Dict, Optional, Sequence, Tuple, Union

import numpy as np

from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import MIN_MAZE_DIMENSION, OPEN_VALUE, WALL_VALUE
from maze_validator import MazeValidator
from utils.coords import in_bounds, point_to_list, to_point

SizeLike = Union[int, Sequence[int]]


class MazeGenerator:
    """Generates perfect mazes and performs wall-removal post-processing.

    Mazes have cells at even [row, col] indices; odd indices hold the walls
    between cells. The output shape is exactly the requested size.
    """

    def __init__(self) -> None:
        self._algorithms = {
            "dfs": generate_dfs,
            "prim": generate_prim,
        }

    def generate(
        self,
        algorithm: str,
        size: SizeLike,
        start_point: Sequence[int] = (0, 0),
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or [rows, cols] dimensions (each >= 3).
            start_point: [row, column] starting point, default [0, 0]. The
                requested point is kept as the start and is always open.
            seed: optional random seed for reproducibility.

        The end point is the bottom-right corner [rows-1, cols-1] (or [0, 0]
        if that equals the start). Corners that are not on a cell position
        are connected to the nearest cell with a short carved connector.

        Returns:
            dict with success (bool), error (str or None), algorithm,
            maze_matrix (numpy.ndarray uint8 or None), start_point,
            end_point (lists [row, col] or None), generation_time (seconds).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
        try:
            name = self._normalize_algorithm(algorithm)
            shape = self._parse_size(size)
            requested = to_point(start_point, "start_point")
            if not in_bounds(requested, shape):
                raise ValueError(f"start_point {list(requested)} is out of bounds for maze size {shape}")
            cell_start = (requested[0] - requested[0] % 2, requested[1] - requested[1] % 2)

            end_raw = (shape[0] - 1, shape[1] - 1)
            if end_raw == requested:
                end_raw = (0, 0)
            end_cell = (end_raw[0] - end_raw[0] % 2, end_raw[1] - end_raw[1] % 2)

            rng = np.random.default_rng(seed)

            t0 = time.perf_counter()
            maze = self._algorithms[name](shape, cell_start, rng)
            self._connect_point(maze, requested, cell_start)
            self._connect_point(maze, end_raw, end_cell)
            elapsed = time.perf_counter() - t0
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        report = MazeValidator().validate(maze, requested, end_raw, require_connected=True)
        if not report["valid"]:
            result["error"] = "Generated maze failed validation: " + report["message"]
            return result

        result.update(
            {
                "success": True,
                "algorithm": name,
                "maze_matrix": maze,
                "start_point": point_to_list(requested),
                "end_point": point_to_list(end_raw),
                "generation_time": elapsed,
            }
        )
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls and verify connectivity.

        Border walls are kept so the maze outline stays intact. Removing a wall
        can only add passages, so connectivity is preserved; the result is
        verified after removal anyway.

        Args:
            maze_matrix: 2D maze matrix (0 open, 1 wall).
            wall_count: number of walls to remove (clamped to available interior walls).
            seed: optional random seed.

        Returns:
            New uint8 maze matrix with the walls removed.

        Raises:
            TypeError / ValueError with a descriptive message on invalid input.
        """
        report = MazeValidator().validate(maze_matrix, require_connected=True)
        if not report["valid"]:
            raise ValueError("Invalid maze matrix: " + report["message"])
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        candidates = np.argwhere(maze[1:rows - 1, 1:cols - 1] == WALL_VALUE) + 1
        walls_before = int(np.count_nonzero(maze == WALL_VALUE))

        rng = np.random.default_rng(seed)
        order = rng.permutation(len(candidates))
        to_remove = min(int(wall_count), len(candidates))
        removed = 0
        for index in order[:to_remove]:
            r, c = candidates[index]
            maze[r, c] = OPEN_VALUE
            removed += 1

        if wall_count > 0 and removed == 0:
            raise ValueError("No removable interior walls found in the maze")

        walls_after = int(np.count_nonzero(maze == WALL_VALUE))
        if walls_before - walls_after != removed:
            raise ValueError("Wall removal verification failed: wall count mismatch")

        final_report = MazeValidator().validate(maze, require_connected=True)
        if not final_report["valid"]:
            raise ValueError("Wall removal broke maze connectivity: " + final_report["message"])
        return maze

    @staticmethod
    def _connect_point(maze: np.ndarray, point: Tuple[int, int], cell: Tuple[int, int]) -> None:
        """Open a point and carve an L-shaped connector to its cell position."""
        r, c = point
        sr, sc = cell
        if (r, c) == (sr, sc):
            maze[r, c] = OPEN_VALUE
            return
        maze[r, c] = OPEN_VALUE
        row_step = -1 if sr < r else 1
        for row in range(r, sr + row_step, row_step):
            maze[row, c] = OPEN_VALUE
        col_step = -1 if sc < c else 1
        for col in range(c, sc + col_step, col_step):
            maze[sr, col] = OPEN_VALUE

    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower()
        if name not in ("dfs", "prim"):
            raise ValueError(f"Unsupported algorithm '{algorithm}'. Supported: dfs, prim")
        return name

    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise TypeError("size must be an integer or a [rows, cols] pair, got bool")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
            if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in size):
                raise TypeError("size dimensions must be integers")
            rows, cols = int(size[0]), int(size[1])
        else:
            raise TypeError("size must be an integer or a [rows, cols] pair")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got rows={rows}, cols={cols}")
        if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
            raise ValueError(f"maze dimensions must be at least {MIN_MAZE_DIMENSION}, got {rows}x{cols}")
        return rows, cols
