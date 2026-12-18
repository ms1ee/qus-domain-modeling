"""Maze generation facade plus post-processing (wall removal)."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    check_maze_matrix,
    farthest_open_cell,
    normalize_point,
    reachable_cells,
)
from algorithms.dfs_generator import DFSMazeGenerator
from algorithms.prim_generator import PrimMazeGenerator
from config import (
    DEFAULT_START_POINT,
    GENERATOR_ALGORITHMS,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    WALL_VALUE,
)


class MazeGenerator:
    """Generate mazes with DFS or Prim and remove walls from existing mazes.

    Mazes have shape equal to the requested size. Cells sit at odd
    row/column indices; the remaining indices are walls or passages.
    A start point is snapped to the nearest cell position if needed.
    """

    GENERATORS = {"dfs": DFSMazeGenerator, "prim": PrimMazeGenerator}

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        self.algorithm_name: Optional[str] = None
        self.size: Optional[List[int]] = None
        self.start_point: Optional[List[int]] = None
        self.memory: List[Any] = []
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.generation_time: float = 0.0
        self.removed_count: int = 0

    # ------------------------------------------------------------------ #
    # Input handling
    # ------------------------------------------------------------------ #
    @staticmethod
    def _check_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise ValueError(
                f"algorithm must be a string, got {type(algorithm).__name__}"
            )
        key = algorithm.strip().lower()
        if key not in GENERATOR_ALGORITHMS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; "
                f"expected one of {list(GENERATOR_ALGORITHMS)}"
            )
        return key

    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise TypeError("size must be an integer or a (rows, cols) pair")
        if isinstance(size, (int, np.integer)):
            dims = [int(size), int(size)]
        elif isinstance(size, (list, tuple)) and len(size) == 2:
            if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in size):
                raise TypeError("size dimensions must be integers")
            dims = [int(size[0]), int(size[1])]
        else:
            raise TypeError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
        for dim in dims:
            if dim < 0:
                raise ValueError(f"negative maze size is not allowed: {dim}")
            if dim < MIN_MAZE_SIZE:
                raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {dim}")
            if dim > MAX_MAZE_SIZE:
                raise ValueError(f"maze size must be at most {MAX_MAZE_SIZE}, got {dim}")
        return dims[0], dims[1]

    @staticmethod
    def _resolve_start(start_point: Any, rows: int, cols: int) -> List[int]:
        """Validate the start point and snap it onto a cell position (odd indices)."""
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        point = normalize_point(start_point, "start_point")
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"start_point {point} is out of bounds for maze of size {(rows, cols)}"
            )
        last_row = 2 * ((rows - 1) // 2) - 1
        last_col = 2 * ((cols - 1) // 2) - 1
        g_row = min(max(point[0], 1), last_row)
        g_col = min(max(point[1], 1), last_col)
        if g_row % 2 == 0:
            g_row += 1
        if g_col % 2 == 0:
            g_col += 1
        return [g_row, g_col]

    # ------------------------------------------------------------------ #
    # Generation
    # ------------------------------------------------------------------ #
    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Optional[List[int]] = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); each dimension at least 3.
            start_point: [row, col] starting point (default [0, 0]).
            seed: Optional seed overriding the instance seed.

        Returns:
            dict with keys: success, error, maze_matrix (uint8 ndarray or None),
            start_point, end_point, size, generation_time, algorithm.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "size": None,
            "generation_time": 0.0,
        }
        try:
            key = self._check_algorithm(algorithm)
            rows, cols = self._parse_size(size)
            start = self._resolve_start(start_point, rows, cols)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        generator_seed = seed if seed is not None else self.seed
        generator = self.GENERATORS[key](rows, cols, start, seed=generator_seed)
        began = time.perf_counter()
        maze = generator.generate()
        elapsed = time.perf_counter() - began
        end = farthest_open_cell(maze, start)

        self.algorithm_name = key
        self.size = [rows, cols]
        self.start_point = list(start)
        self.memory = list(generator.memory)
        self.maze_map = maze
        self.maze_state = getattr(generator, "maze_state", None)
        self.generation_time = elapsed

        result.update(
            success=True,
            maze_matrix=maze,
            start_point=list(start),
            end_point=list(end),
            size=[rows, cols],
            generation_time=elapsed,
        )
        return result

    # ------------------------------------------------------------------ #
    # Post-processing
    # ------------------------------------------------------------------ #
    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Randomly open up to wall_count interior walls between cells.

        Only walls separating two cell positions (border walls and corner
        pillars are never touched) are candidates. Removing walls never
        disconnects a maze, and the result is verified after removal.

        Returns:
            A new uint8 maze matrix with the chosen walls set to 0.

        Raises:
            TypeError, ValueError: On invalid input.
            RuntimeError: If connectivity could not be preserved.
        """
        maze = check_maze_matrix(maze_matrix).astype(np.uint8, copy=True)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == WALL_VALUE and (r + c) % 2 == 1
        ]
        count = min(wall_count, len(candidates))
        chosen = self.rng.sample(candidates, count) if count else []

        open_cells = np.argwhere(maze == 0)
        origin = (int(open_cells[0][0]), int(open_cells[0][1])) if len(open_cells) else None
        before = len(reachable_cells(maze, origin)) if origin else 0
        ones_before = int(np.count_nonzero(maze == WALL_VALUE))

        for r, c in chosen:
            maze[r, c] = 0

        if origin is not None:
            after = len(reachable_cells(maze, origin))
            if after < before:
                raise RuntimeError("wall removal broke maze connectivity")
        for r, c in chosen:
            if maze[r, c] != 0:
                raise RuntimeError(f"wall at {(r, c)} was not removed")
        ones_after = int(np.count_nonzero(maze == WALL_VALUE))
        if ones_before - ones_after != count:
            raise RuntimeError("wall removal count verification failed")

        self.removed_count = count
        return maze
