"""Maze generation facade supporting the DFS and PRIM algorithms."""

from __future__ import annotations

import random
import time
from numbers import Integral
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import OPEN, WALL, bfs_distances, is_connected, normalize_maze, \
    open_neighbors, to_coordinate
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generates mazes, removes walls, and reports generation statistics.

    Mazes have wall/open cells on a grid. Cells sit at odd [row, column]
    positions, so a start point given at an even coordinate is snapped to the
    nearest valid cell; the returned start_point is the actual start used.

    Attributes:
        algorithm_name: last algorithm used.
        size: (rows, cols) of the last generated maze.
        start_point: start coordinate of the last generated maze.
        last_removed_count: number of walls removed by the last remove_walls call.
        is_connected_after_removal: connectivity result of the last remove_walls call.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")
    MIN_SIZE = 2

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.algorithm_name: Optional[str] = None
        self.size: Optional[Tuple[int, int]] = None
        self.start_point: Optional[List[int]] = None
        self.last_removed_count: int = 0
        self.is_connected_after_removal: bool = False
        self._rng = random.Random(seed)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _parse_size(size: Any) -> Tuple[int, int]:
        """Return (rows, cols) from an int or a 2-element sequence."""
        if isinstance(size, np.ndarray):
            size = size.tolist()
        if isinstance(size, bool):
            raise ValueError("Maze size must be an integer or a (rows, columns) pair")
        if isinstance(size, Integral):
            rows = cols = int(size)
        elif isinstance(size, (list, tuple)) and len(size) == 2 and all(
            isinstance(item, Integral) and not isinstance(item, bool) for item in size
        ):
            rows, cols = int(size[0]), int(size[1])
        else:
            raise ValueError("Maze size must be an integer or a (rows, columns) pair")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"Maze size must be positive, got {(rows, cols)}")
        if rows < MazeGenerator.MIN_SIZE or cols < MazeGenerator.MIN_SIZE:
            raise ValueError(
                f"Maze size must be at least {MazeGenerator.MIN_SIZE} in each dimension, "
                f"got {(rows, cols)}"
            )
        return rows, cols

    @staticmethod
    def _parse_start(start_point: Any, rows: int, cols: int) -> Tuple[int, int]:
        """Validate the start point and snap it onto the cell lattice."""
        if start_point is None:
            start_point = [0, 0]
        row, col = to_coordinate(start_point, "start_point")
        if not (0 <= row < rows and 0 <= col < cols):
            raise ValueError(
                f"Start point {[row, col]} is out of bounds for a maze of size {rows}x{cols}"
            )
        if row % 2 == 0:
            row = row + 1 if row + 1 < rows else row - 1
        if col % 2 == 0:
            col = col + 1 if col + 1 < cols else col - 1
        return row, col

    @staticmethod
    def _farthest_cell(maze: np.ndarray, start: Tuple[int, int]) -> Tuple[int, int]:
        """Return the open cell farthest (in steps) from start."""
        dist = bfs_distances(maze, start)
        index = int(np.argmax(dist))
        row, col = np.unravel_index(index, dist.shape)
        return int(row), int(col)

    # ---------------------------------------------------------------- public API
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
            size: int or (rows, columns).
            start_point: [row, column] start; defaults to [0, 0].
            seed: optional seed for reproducible output.

        Returns:
            dict with keys maze_matrix (uint8 ndarray or None), start_point,
            end_point, generation_time (seconds), algorithm, success, error.
        """
        response: Dict[str, Any] = {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "success": False,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in self.SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"Unsupported generation algorithm {algorithm!r}; "
                    f"choose from {self.SUPPORTED_ALGORITHMS}"
                )
            name = algorithm.lower()
            rows, cols = self._parse_size(size)
            start = self._parse_start(start_point, rows, cols)
            rng = random.Random(seed) if seed is not None else self._rng

            generator = DFSGenerator(rng) if name == "dfs" else PrimGenerator(rng)
            begin = time.perf_counter()
            maze = generator.generate(rows, cols, start)
            elapsed = time.perf_counter() - begin

            end = self._farthest_cell(maze, start)
            self.algorithm_name = name
            self.size = (rows, cols)
            self.start_point = [start[0], start[1]]
            response.update(
                maze_matrix=maze,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
                generation_time=elapsed,
                algorithm=name,
                success=True,
            )
        except ValueError as exc:
            response["error"] = str(exc)
        return response

    def remove_walls(
        self,
        maze_matrix: Any,
        wall_count: int,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Randomly remove interior walls and verify connectivity.

        Only walls touching at least one open cell are removed, so removal
        never splits open regions. The result is verified with a connectivity
        check (stored in ``is_connected_after_removal``) and the number of
        removed walls is verified against the matrices (``last_removed_count``).

        Args:
            maze_matrix: original maze matrix.
            wall_count: maximum number of walls to remove (>= 0).
            seed: optional seed for reproducible removal.

        Returns:
            optimized uint8 maze matrix.

        Raises:
            ValueError: for invalid matrices or wall_count values.
        """
        maze = normalize_maze(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, Integral):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        rng = random.Random(seed) if seed is not None else self._rng
        rows, cols = maze.shape
        was_connected = is_connected(maze)
        result = maze.copy()

        candidates = [
            (row, col)
            for row in range(1, rows - 1)
            for col in range(1, cols - 1)
            if result[row, col] == WALL
        ]
        rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if open_neighbors(result, (row, col)):
                result[row, col] = OPEN
                removed += 1

        walls_before = int(np.sum(maze == WALL))
        walls_after = int(np.sum(result == WALL))
        if walls_before - walls_after != removed:
            raise ValueError("Wall removal verification failed: wall counts do not match")

        self.last_removed_count = removed
        self.is_connected_after_removal = is_connected(result)
        if was_connected and not self.is_connected_after_removal:
            raise ValueError("Wall removal disconnected the maze")
        return result
