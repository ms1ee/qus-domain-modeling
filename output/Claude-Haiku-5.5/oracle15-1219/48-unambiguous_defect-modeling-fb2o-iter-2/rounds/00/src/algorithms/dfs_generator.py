"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from maze_common import (
    DIRECTIONS,
    OPEN,
    cell_dimensions,
    end_point_for,
    pad_to_size,
    resolve_size,
    resolve_start_cell,
)


class DFSGenerator:
    """Generates perfect mazes with an iterative DFS using an explicit stack.

    Attributes:
        maze_map: uint8 matrix in cell layout (1 = wall, 0 = passage).
        maze_state: bool matrix of visited logical cells.
        memory: DFS stack of states (logical cell coordinates).
    """

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int]] = []
        self.size: Optional[Tuple[int, int]] = None
        self.start_point: Optional[List[int]] = None

    def generate(self, size: Any, start_point: Any = (0, 0)) -> Dict[str, Any]:
        """Generate a maze of the given matrix size.

        Returns a dict with maze_matrix (uint8, values 0/1), generation_time,
        start_point and end_point ([row, col] open cells).
        Raises ValueError for invalid size or start_point.
        """
        dims = resolve_size(size)
        rc, cc = cell_dimensions(dims)
        start_cell = resolve_start_cell(start_point, dims)

        began = time.perf_counter()
        height, width = 2 * rc + 1, 2 * cc + 1
        maze_map = np.ones((height, width), dtype=np.uint8)
        maze_state = np.zeros((rc, cc), dtype=bool)

        sr, sc = start_cell
        maze_map[2 * sr + 1, 2 * sc + 1] = OPEN
        maze_state[sr, sc] = True
        stack: List[Tuple[int, int]] = [start_cell]
        self.memory = stack

        while stack:
            r, c = stack[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rc and 0 <= nc < cc and not maze_state[nr, nc]:
                    options.append((nr, nc, dr, dc))
            if not options:
                stack.pop()
                continue
            nr, nc, dr, dc = self.rng.choice(options)
            maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = OPEN
            maze_map[2 * nr + 1, 2 * nc + 1] = OPEN
            maze_state[nr, nc] = True
            stack.append((nr, nc))

        elapsed = time.perf_counter() - began

        self.maze_map = maze_map
        self.maze_state = maze_state
        self.size = dims
        self.start_point = [2 * sr + 1, 2 * sc + 1]

        return {
            "maze_matrix": pad_to_size(maze_map, dims),
            "generation_time": float(elapsed),
            "start_point": list(self.start_point),
            "end_point": end_point_for(dims),
        }
