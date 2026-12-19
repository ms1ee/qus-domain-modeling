"""Depth-first (recursive backtracker) maze generation."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from maze_common import (
    DIRECTIONS,
    OPEN,
    WALL,
    carve_connection,
    cell_dimensions,
    pad_to_size,
    plan_start,
    resolve_size,
)


def connect_endpoints(full: np.ndarray, size: Tuple[int, int], start_pt: List[int]) -> List[int]:
    """Open and connect the requested start and the default end point [h-2, w-2].

    Both points are opened and linked to the nearest logical cell, so they are always
    open cells in one connected region. Returns the end point as [row, col].
    """
    start_coord = (int(start_pt[0]), int(start_pt[1]))
    _, _, start_target = plan_start(start_coord, size)
    carve_connection(full, start_coord, start_target)

    end_pt, _, end_target = plan_start([size[0] - 2, size[1] - 2], size)
    carve_connection(full, (int(end_pt[0]), int(end_pt[1])), end_target)
    return [int(end_pt[0]), int(end_pt[1])]


class DFSGenerator:
    """Generates perfect mazes with an iterative DFS using an explicit stack.

    Attributes:
        maze_map: uint8 matrix in cell layout (1 = open, 0 = wall).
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

        The requested start point is opened and connected to the maze, so the
        returned start_point equals the requested one and is an open cell.
        The end point is [h-2, w-2], also open and connected.
        Returns maze_matrix (uint8, 0/1), generation_time, start_point, end_point.
        Raises ValueError for invalid size or start_point.
        """
        dims = resolve_size(size)
        rc, cc = cell_dimensions(dims)
        start_pt, start_cell, _ = plan_start(start_point, dims)

        began = time.perf_counter()
        maze_map = np.full((2 * rc + 1, 2 * cc + 1), WALL, dtype=np.uint8)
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

        full = pad_to_size(maze_map, dims)
        end_pt = connect_endpoints(full, dims, list(start_pt))
        elapsed = time.perf_counter() - began

        self.maze_map = maze_map
        self.maze_state = maze_state
        self.size = dims
        self.start_point = list(start_pt)

        return {
            "maze_matrix": full,
            "generation_time": float(elapsed),
            "start_point": list(start_pt),
            "end_point": end_pt,
        }
