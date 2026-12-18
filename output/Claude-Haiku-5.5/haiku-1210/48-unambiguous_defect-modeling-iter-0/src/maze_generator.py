"""Maze generation (DFS and Prim) and post-processing (wall removal)."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from algorithms.common import OPEN, WALL, check_maze_matrix, count_open_components, normalize_point
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import GENERATION_ALGORITHMS


class MazeGenerator:
    """Facade that generates mazes and optionally removes walls."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.last_removed_walls = 0

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Any = None,
        wall_count: int = 0,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per dimension (int or (rows, cols)).
                The returned matrix has shape (2*rows+1, 2*cols+1).
            start_point: [row, col] in matrix coordinates; None means [0, 0].
            wall_count: optional number of walls to remove after generation.

        Returns:
            dict with keys maze_matrix, start_point, end_point, generation_time,
            algorithm, size, error (None on success).
        """
        try:
            name = self._check_algorithm(algorithm)
            rows, cols = self._parse_size(size)
            matrix_shape = (2 * rows + 1, 2 * cols + 1)
            raw_start = [0, 0] if start_point is None else start_point
            s_row, s_col = normalize_point(raw_start, "start_point", matrix_shape)
            start_cell = (min(s_row // 2, rows - 1), min(s_col // 2, cols - 1))

            generator = DFSGenerator(self._rng) if name == "dfs" else PrimGenerator(self._rng)
            began = time.perf_counter()
            maze = generator.generate(rows, cols, start_cell)
            elapsed = time.perf_counter() - began

            if wall_count:
                maze = self.remove_walls(maze, wall_count)
        except (ValueError, TypeError) as exc:
            return {
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": None,
                "size": None,
                "error": str(exc),
            }

        return {
            "maze_matrix": maze,
            "start_point": [2 * start_cell[0] + 1, 2 * start_cell[1] + 1],
            "end_point": [2 * rows - 1, 2 * cols - 1],
            "generation_time": float(elapsed),
            "algorithm": name,
            "size": (rows, cols),
            "error": None,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly open up to ``wall_count`` interior walls between open passages.

        Removing walls never disconnects a connected maze; connectivity and the
        removal count are verified after the operation.

        Raises:
            ValueError: on invalid matrix, invalid wall_count, or disconnected input.
            RuntimeError: if the post-removal verification fails.
        """
        errors = check_maze_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        walls = np.asarray(maze_matrix).astype(np.uint8).copy()
        if count_open_components(walls) != 1:
            raise ValueError("input maze must be a single connected region before wall removal")

        height, width = walls.shape
        candidates: List[Tuple[int, int]] = []
        for row in range(1, height - 1):
            for col in range(1, width - 1):
                if walls[row, col] != WALL:
                    continue
                vertical = walls[row - 1, col] == OPEN and walls[row + 1, col] == OPEN
                horizontal = walls[row, col - 1] == OPEN and walls[row, col + 1] == OPEN
                if vertical or horizontal:
                    candidates.append((row, col))

        self._rng.shuffle(candidates)
        to_remove = candidates[: int(wall_count)]
        before = int(walls.sum())
        for row, col in to_remove:
            walls[row, col] = OPEN

        removed = before - int(walls.sum())
        if removed != len(to_remove):
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_open_components(walls) != 1:
            raise RuntimeError("wall removal verification failed: maze became disconnected")
        self.last_removed_walls = removed
        return walls

    @staticmethod
    def _check_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str) or algorithm.lower() not in GENERATION_ALGORITHMS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; "
                f"supported: {', '.join(GENERATION_ALGORITHMS)}"
            )
        return algorithm.lower()

    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int]:
        if isinstance(size, (list, tuple)):
            if len(size) != 2:
                raise ValueError(f"size must be an int or a (rows, cols) pair, got {size!r}")
            dims: Sequence[Any] = size
        else:
            dims = (size, size)
        parsed = []
        for dim in dims:
            if isinstance(dim, bool) or not isinstance(dim, (int, np.integer)):
                raise ValueError(f"maze size must be an integer, got {dim!r}")
            if dim <= 0:
                raise ValueError(f"maze size must be positive, got {dim}")
            parsed.append(int(dim))
        return parsed[0], parsed[1]
