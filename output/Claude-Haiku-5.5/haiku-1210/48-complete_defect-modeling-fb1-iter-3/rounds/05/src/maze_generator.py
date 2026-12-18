"""High-level maze generation and post-processing."""
from __future__ import annotations

import random
import time
from typing import Optional, Tuple

import numpy as np

from algorithms.common import (
    OPEN_CELL,
    is_fully_connected,
    to_coordinate,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config
from maze_validator import MazeValidator

SUPPORTED_GENERATORS = ("dfs", "prim")


def normalize_size(size) -> Tuple[int, int]:
    """Convert a size (int or (rows, cols)) into matrix dimensions.

    The returned dimensions equal the requested size. Cells are placed at
    even matrix indices; an even dimension simply leaves the last matrix
    row/column as a wall border.

    Raises:
        TypeError: if size is not an integer or pair of integers.
        ValueError: if a dimension is not positive.
    """
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size must be an int or a (rows, cols) pair")
        rows, cols = size
    else:
        rows = cols = size
    for value in (rows, cols):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError("maze size must be an integer or a pair of integers")
        if value <= 0:
            raise ValueError(f"maze size must be positive, got {value}")
    return int(rows), int(cols)


class MazeGenerator:
    """Generates mazes with DFS or Prim and post-processes them."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config if config is not None else Config()
        self.validator = MazeValidator(strict_mode=False)
        self.last_removed_count = 0

    def generate(self, algorithm, size=None, start_point=None, seed=None) -> dict:
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); the output matrix has exactly this shape.
            start_point: optional [row, column] start; snapped to the cell
                grid (even coordinates).
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, maze_matrix (uint8 ndarray), start_point,
            end_point, start_coordinate, end_coordinate, generation_time,
            algorithm and error_message.
        """
        try:
            return self._generate(algorithm, size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "algorithm": algorithm if isinstance(algorithm, str) else None,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "start_coordinate": None,
                "end_coordinate": None,
                "generation_time": 0.0,
                "error_message": str(exc),
            }

    def _generate(self, algorithm, size, start_point, seed) -> dict:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
        name = algorithm.strip().lower()
        if name not in SUPPORTED_GENERATORS:
            raise ValueError(
                f"Unsupported generator '{algorithm}'. Choose from {list(SUPPORTED_GENERATORS)}"
            )
        if size is None:
            size = self.config.get("default_maze_size", 21)
        rows, cols = normalize_size(size)
        cell_rows = (rows + 1) // 2
        cell_cols = (cols + 1) // 2

        if start_point is None:
            start_point = self.config.get("default_start_point", [0, 0])
        r, c = to_coordinate(start_point, "start_point")
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"start_point {[r, c]} is out of bounds for maze of shape ({rows}, {cols})"
            )
        start_cell = (r // 2, c // 2)
        start_coord = [2 * start_cell[0], 2 * start_cell[1]]
        end_coord = [2 * (cell_rows - 1), 2 * (cell_cols - 1)]

        generator = DFSGenerator() if name == "dfs" else PrimGenerator()
        begin = time.perf_counter()
        matrix = generator.generate(rows, cols, start_cell, seed=seed)
        elapsed = time.perf_counter() - begin
        maze = np.array(matrix, dtype=np.uint8, copy=True)

        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": list(start_coord),
            "end_point": list(end_coord),
            "start_coordinate": list(start_coord),
            "end_coordinate": list(end_coord),
            "generation_time": float(elapsed),
            "error_message": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Remove up to ``wall_count`` interior walls while keeping the maze connected.

        Each candidate wall is opened only if it touches an open passage and
        the maze remains fully connected afterwards. If fewer walls can be
        removed safely, the matrix is returned with as many removed as
        possible. The actual number removed is stored in
        ``self.last_removed_count``.

        Raises:
            TypeError / ValueError: for invalid input, with a descriptive message.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        validation = self.validator.validate(maze_matrix)
        if not validation["valid"]:
            raise ValueError("; ".join(validation["error_messages"]))
        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        if not is_fully_connected(maze):
            raise ValueError("input maze is disconnected; wall removal requires a connected maze")

        rows, cols = maze.shape
        original_walls = int(np.count_nonzero(maze == 1))
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == 1
        ]
        rng = random.Random(seed)
        rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            touches_open = any(
                0 <= r + dr < rows and 0 <= c + dc < cols and maze[r + dr, c + dc] == OPEN_CELL
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            )
            if not touches_open:
                continue
            maze[r, c] = OPEN_CELL
            if is_fully_connected(maze):
                removed += 1
            else:
                maze[r, c] = 1

        remaining_walls = int(np.count_nonzero(maze == 1))
        if remaining_walls != original_walls - removed:
            raise RuntimeError("wall removal verification failed")
        self.last_removed_count = removed
        return maze
