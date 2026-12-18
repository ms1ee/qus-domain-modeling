"""Maze generation facade and wall-removal post-processing."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import cell_grid_size, snap_to_cell, validate_size
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from utils.grid import NEIGHBOR_OFFSETS, coerce_binary_maze, count_components, is_integer

SUPPORTED_ALGORITHMS = ("dfs", "prim")


class MazeGenerator:
    """Creates mazes with DFS or Prim and removes walls from existing mazes."""

    def __init__(self) -> None:
        self.algorithm_name: str = ""
        self.size: int = 0
        self.start_point: List[int] = [0, 0]

    def generate(self, algorithm, size, start_point=None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze dimension (integer >= 3).
            start_point: [row, col] start position (default [0, 0]). Odd
                coordinates are snapped to the enclosing path cell.
            seed: Optional random seed.

        Returns:
            dict with keys: success, maze_matrix (uint8 ndarray or None),
            start_point, end_point, generation_time (seconds), statistics,
            error (message or None), algorithm, size.
        """
        response: Dict[str, Any] = {
            "success": False,
            "algorithm": algorithm,
            "size": size,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
            "error": None,
        }
        try:
            name = self._normalize_algorithm(algorithm)
            n = validate_size(size)
            start = snap_to_cell(start_point if start_point is not None else (0, 0), n)

            generator = DFSGenerator() if name == "dfs" else PrimGenerator()
            began = time.perf_counter()
            maze = generator.generate(n, start, seed=seed)
            elapsed = time.perf_counter() - began

            end = self._choose_end(n, start)
            open_cells = int(np.count_nonzero(maze == 0))

            self.algorithm_name = name
            self.size = n
            self.start_point = [start[0], start[1]]

            response.update(
                success=True,
                maze_matrix=maze,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
                generation_time=float(elapsed),
                statistics={
                    "generation_time_s": float(elapsed),
                    "open_cells": open_cells,
                    "wall_cells": int(n * n - open_cells),
                },
                error=None,
            )
        except (ValueError, TypeError) as exc:
            response["error"] = str(exc)
        except Exception as exc:  # keep the program alive on unexpected failures
            response["error"] = f"Unexpected error during generation: {exc}"
        return response

    def remove_walls(self, maze_matrix, wall_count, seed: Optional[int] = None) -> np.ndarray:
        """Randomly open up to wall_count interior walls.

        Only walls with at least two open neighbours are candidates, so each
        removal creates a loop without touching the outer border. The result
        is verified to keep the same number of connected regions.

        Returns:
            New uint8 matrix in which the removed walls are 0.

        Raises:
            ValueError: if the matrix or wall_count is invalid.
        """
        maze = coerce_binary_maze(maze_matrix)
        if not is_integer(wall_count):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = maze.copy()
        rows, cols = maze.shape
        if wall_count == 0 or rows < 3 or cols < 3:
            return result

        base_components = count_components(maze == 0)
        rng = random.Random(seed)

        candidates: List[Tuple[int, int]] = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] == 1:
                    open_nb = sum(1 for dr, dc in NEIGHBOR_OFFSETS if result[r + dr, c + dc] == 0)
                    if open_nb >= 2:
                        candidates.append((r, c))
        rng.shuffle(candidates)

        for r, c in candidates[:wall_count]:
            result[r, c] = 0

        if count_components(result == 0) > base_components:
            # Fallback: remove walls one at a time, keeping only safe removals
            result = maze.copy()
            removed = 0
            for r, c in candidates:
                if removed >= wall_count:
                    break
                result[r, c] = 0
                if count_components(result == 0) > base_components:
                    result[r, c] = 1
                else:
                    removed += 1

        return result

    @staticmethod
    def _normalize_algorithm(algorithm) -> str:
        if not isinstance(algorithm, str):
            raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
        key = algorithm.strip().lower()
        if key not in SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"Unsupported generation algorithm '{algorithm}'. "
                f"Supported: {', '.join(SUPPORTED_ALGORITHMS)}"
            )
        return key

    @staticmethod
    def _choose_end(size: int, start: Tuple[int, int]) -> Tuple[int, int]:
        """End at the bottom-right cell, or top-left if that equals the start."""
        last = 2 * (cell_grid_size(size) - 1)
        end = (last, last)
        if end == start:
            end = (0, 0)
        return end
