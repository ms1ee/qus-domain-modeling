"""Maze generation facade.

Dispatches to the DFS or Prim generator, times the generation, and provides
wall removal as a post-processing step.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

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

    @staticmethod
    def _connect_point(grid: np.ndarray, point: Tuple[int, int], target: Tuple[int, int]) -> None:
        """Open an L-shaped corridor from ``point`` to ``target`` (in place)."""
        pr, pc = point
        tr, tc = target
        grid[min(pr, tr): max(pr, tr) + 1, pc] = 0
        grid[tr, min(pc, tc): max(pc, tc) + 1] = 0

    def generate(self, algorithm: str, size: Any, start_point: Any = None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze whose matrix has exactly the requested size.

        The requested start point is returned unchanged. If it is not already
        an open cell, a corridor connecting it to the maze is carved so that
        the maze stays connected.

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
            requested = (0, 0) if start_point is None else parse_point(start_point, (rows, cols), "start_point")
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

            target = (2 * start_cell[0] + 1, 2 * start_cell[1] + 1)
            if grid[requested] != 0:
                self._connect_point(grid, requested, target)

            result.update(
                success=True,
                algorithm=key,
                maze_matrix=grid,
                start_point=[requested[0], requested[1]],
                end_point=[height - 2, width - 2],
                generation_time=elapsed,
                size=[rows, cols],
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"unexpected generation failure: {exc}"
        return result

    @staticmethod
    def _removal_candidates(work: np.ndarray) -> List[Tuple[int, int]]:
        """Interior walls that touch at least one open cell."""
        rows, cols = work.shape
        candidates: List[Tuple[int, int]] = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if work[r, c] != 1:
                    continue
                if (
                    work[r - 1, c] == 0
                    or work[r + 1, c] == 0
                    or work[r, c - 1] == 0
                    or work[r, c + 1] == 0
                ):
                    candidates.append((r, c))
        return candidates

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls while keeping the maze connected.

        Candidates are interior walls adjacent to at least one open cell. Such a
        wall always merges into an existing open region when removed, so the
        number of connected regions cannot grow. Passes repeat until
        ``wall_count`` walls are removed or no further wall can be removed.
        Connectivity is verified once at the end.

        Args:
            maze_matrix: Maze matrix of 0 (open) and 1 (wall) values.
            wall_count: Number of walls to remove (non-negative).
            seed: Optional random seed.

        Returns:
            A new uint8 maze matrix with walls removed.

        Raises:
            ValueError: If the inputs are invalid.
            RuntimeError: If post-removal verification fails.
        """
        grid = as_matrix(maze_matrix)
        if not np.isin(grid, [0, 1]).all():
            raise ValueError("maze_matrix may only contain 0 (open) and 1 (wall) values")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        work = np.array(grid, dtype=np.uint8, copy=True)
        rng = random.Random(seed)

        baseline = count_components(work == 0)
        before_walls = int(np.count_nonzero(work))
        removed = 0
        while removed < wall_count:
            candidates = self._removal_candidates(work)
            if not candidates:
                break
            rng.shuffle(candidates)
            progressed = False
            for r, c in candidates:
                if removed >= wall_count:
                    break
                if work[r, c] != 1:
                    continue
                work[r, c] = 0
                removed += 1
                progressed = True
            if not progressed:
                break

        after_walls = int(np.count_nonzero(work))
        if after_walls != before_walls - removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_components(work == 0) > baseline:
            raise RuntimeError("wall removal verification failed: maze became disconnected")
        self.last_removed_count = removed
        return work
