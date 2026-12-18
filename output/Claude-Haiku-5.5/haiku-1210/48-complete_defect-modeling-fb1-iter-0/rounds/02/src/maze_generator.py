"""Maze generation facade.

Dispatches to the DFS or Prim generator, times the generation, and provides
wall removal as a post-processing step.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms._common import (
    as_matrix,
    count_components,
    parse_point,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Configuration


class MazeGenerator:
    """Generates mazes and applies post-processing."""

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, configuration: Optional[Configuration] = None) -> None:
        self.name = "MazeGenerator"
        self.configuration = configuration if configuration is not None else Configuration()
        self.last_removed_count = 0

    @staticmethod
    def _parse_size(size: Any) -> tuple:
        """Convert ``size`` (int or [rows, cols]) into validated dimensions."""
        if size is None:
            raise ValueError("size must not be None")
        if isinstance(size, (int, np.integer)) and not isinstance(size, (bool, np.bool_)):
            dims = (int(size), int(size))
        else:
            if isinstance(size, (str, bytes)):
                raise ValueError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
            try:
                items = list(size)
            except TypeError as exc:
                raise ValueError(f"size must be an integer or a (rows, cols) pair, got {size!r}") from exc
            if len(items) != 2:
                raise ValueError(f"size must contain exactly two values, got {size!r}")
            for value in items:
                if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                    raise ValueError(f"size values must be integers, got {value!r}")
            dims = (int(items[0]), int(items[1]))
        rows, cols = dims
        if rows <= 0 or cols <= 0:
            raise ValueError(f"size must be positive, got {dims}")
        if rows < 3 or cols < 3:
            raise ValueError(f"size must be at least 3x3, got {dims}")
        return rows, cols

    def _normalize_algorithm(self, algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
        key = algorithm.strip().lower()
        if key not in self.ALGORITHMS:
            raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim")
        return key

    def generate(self, algorithm: str, size: Any, start_point: Any = None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze whose matrix has exactly the requested size.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze dimension (int) or [rows, cols].
            start_point: [row, col] starting position; defaults to [0, 0].
            seed: Optional random seed for reproducibility.

        Returns:
            Dict with keys: success, error, algorithm, maze_matrix (uint8
            ndarray of 0/1 with shape equal to size), start_point, end_point,
            generation_time, size.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
        try:
            key = self._normalize_algorithm(algorithm)
            rows, cols = self._parse_size(size)
            cell_rows, cell_cols = rows // 2, cols // 2
            height, width = 2 * cell_rows + 1, 2 * cell_cols + 1
            requested = (0, 0) if start_point is None else parse_point(start_point, (height, width), "start_point")
            start_cell = (min(requested[0] // 2, cell_rows - 1), min(requested[1] // 2, cell_cols - 1))

            rng = random.Random(seed)
            generator = self.ALGORITHMS[key]()
            t0 = time.perf_counter()
            grid = generator.generate(cell_rows, cell_cols, start_cell, rng)
            elapsed = time.perf_counter() - t0

            grid = np.asarray(grid, dtype=np.uint8)
            if not np.isin(grid, [0, 1]).all():
                raise ValueError("generated maze contains values other than 0 and 1")
            # Crop to the requested size (removes at most the outer bottom/right
            # boundary row/column for even sizes; cells and connectivity are kept).
            grid = np.array(grid[:rows, :cols], dtype=np.uint8, copy=True)

            result.update(
                success=True,
                algorithm=key,
                maze_matrix=grid,
                start_point=[2 * start_cell[0] + 1, 2 * start_cell[1] + 1],
                end_point=[height - 2, width - 2],
                generation_time=elapsed,
                size=[rows, cols],
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"unexpected generation failure: {exc}"
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls while keeping the maze connected.

        Only walls that separate two open cells are candidates. Each removal is
        accepted only if the number of connected open regions does not grow.

        Args:
            maze_matrix: Maze matrix of 0 (open) and 1 (wall) values.
            wall_count: Number of walls to attempt to remove (non-negative).
            seed: Optional random seed.

        Returns:
            A new uint8 maze matrix with walls removed.

        Raises:
            ValueError: If the inputs are invalid.
        """
        grid = as_matrix(maze_matrix)
        if not np.isin(grid, [0, 1]).all():
            raise ValueError("maze_matrix may only contain 0 (open) and 1 (wall) values")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        work = np.array(grid, dtype=np.uint8, copy=True)
        rows, cols = work.shape
        rng = random.Random(seed)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if work[r, c] == 1:
                    vertical = work[r - 1, c] == 0 and work[r + 1, c] == 0
                    horizontal = work[r, c - 1] == 0 and work[r, c + 1] == 0
                    if vertical or horizontal:
                        candidates.append((r, c))
        rng.shuffle(candidates)

        baseline = count_components(work == 0)
        before_walls = int(np.count_nonzero(work))
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            work[r, c] = 0
            if count_components(work == 0) <= baseline:
                removed += 1
            else:
                work[r, c] = 1

        after_walls = int(np.count_nonzero(work))
        if after_walls != before_walls - removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_components(work == 0) > baseline:
            raise RuntimeError("wall removal verification failed: maze became disconnected")
        self.last_removed_count = removed
        return work
