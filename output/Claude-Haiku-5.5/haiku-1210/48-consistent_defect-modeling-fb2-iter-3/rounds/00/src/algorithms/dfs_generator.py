"""Depth-first (recursive backtracker) maze generation.

The maze is built on a cell grid whose cells sit at even row/column indices.
Walls between cells live at odd indices, so the result is a perfect maze:
acyclic and fully connected.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import PATH_VALUE, WALL_VALUE, normalize_point, parse_size

DEFAULT_START: Tuple[int, int] = (0, 0)


class DFSGenerator:
    """Iterative DFS maze builder using explicit memory of the DFS stack."""

    def __init__(self, rows: int, cols: int, rng: Optional[random.Random] = None) -> None:
        self.rows = rows
        self.cols = cols
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)  # 0 unvisited, 1 visited
        self.memory: List[Tuple[int, int]] = []

    def generate(self, start: Tuple[int, int]) -> np.ndarray:
        """Carve a maze starting from the cell ``start`` (already normalized)."""
        start_row, start_col = start
        self.maze_map[start_row, start_col] = PATH_VALUE
        self.maze_state[start_row, start_col] = 1
        self.memory = [(start_row, start_col)]

        while self.memory:
            row, col = self.memory[-1]
            candidates: List[Tuple[int, int]] = []
            for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                n_row, n_col = row + d_row, col + d_col
                if (
                    0 <= n_row < self.rows
                    and 0 <= n_col < self.cols
                    and not self.maze_state[n_row, n_col]
                ):
                    candidates.append((n_row, n_col))
            if candidates:
                n_row, n_col = self.rng.choice(candidates)
                self.maze_map[(row + n_row) // 2, (col + n_col) // 2] = PATH_VALUE
                self.maze_map[n_row, n_col] = PATH_VALUE
                self.maze_state[n_row, n_col] = 1
                self.memory.append((n_row, n_col))
            else:
                self.memory.pop()
        return self.maze_map


def normalize_start(start_point: Any, shape: Tuple[int, int]) -> Tuple[int, int]:
    """Snap a start coordinate to the enclosing even-indexed cell."""
    row, col = normalize_point(start_point, shape, "start_point")
    return row - row % 2, col - col % 2


def end_cell(rows: int, cols: int, start: Tuple[int, int]) -> Tuple[int, int]:
    """Bottom-right cell, unless it coincides with the start."""
    end = ((rows - 1) // 2 * 2, (cols - 1) // 2 * 2)
    if end == start:
        end = (0, 0)
    return end


def generate_dfs_maze(
    size: Any, start_point: Any = None, seed: Optional[int] = None
) -> Dict[str, Any]:
    """Generate a DFS maze.

    Returns a dict with keys: maze_matrix (uint8, 0 path / 1 wall), start_point,
    end_point ([row, col] lists), generation_time (seconds), size, algorithm.
    """
    rows, cols = parse_size(size)
    raw_start = DEFAULT_START if start_point is None else start_point
    start = normalize_start(raw_start, (rows, cols))
    rng = random.Random(seed)

    began = time.perf_counter()
    generator = DFSGenerator(rows, cols, rng)
    maze = generator.generate(start)
    elapsed = time.perf_counter() - began

    end = end_cell(rows, cols, start)
    return {
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": [end[0], end[1]],
        "generation_time": float(elapsed),
        "size": [rows, cols],
        "algorithm": "dfs",
    }
