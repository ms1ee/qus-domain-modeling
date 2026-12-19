"""Prim's algorithm based maze generation."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from maze_common import (
    DIRECTIONS,
    OPEN,
    OPPOSITE,
    WALL,
    cell_dimensions,
    pad_to_size,
    plan_start,
    resolve_size,
)
from algorithms.dfs_generator import connect_endpoints


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    The logical grid is stored as a vector of depth 5 per cell:
        channel 0      -> visit flag
        channels 1..4  -> wall status towards N, S, W, E (True = wall present)
    `visit_flags` and `wall_status` are views into that vector.
    `memory` holds the frontier edges (row, col, direction).
    """

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.cell_vector: Optional[np.ndarray] = None
        self.visit_flags: Optional[np.ndarray] = None
        self.wall_status: Optional[np.ndarray] = None
        self.memory: List[Tuple[int, int, int]] = []
        self.size: Optional[Tuple[int, int]] = None
        self.start_point: Optional[List[int]] = None

    @staticmethod
    def _push_frontier(
        frontier: List[Tuple[int, int, int]],
        visited: np.ndarray,
        r: int,
        c: int,
        rc: int,
        cc: int,
    ) -> None:
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rc and 0 <= nc < cc and not visited[nr, nc]:
                frontier.append((r, c, d))

    @staticmethod
    def _walls_to_matrix(walls: np.ndarray, rc: int, cc: int) -> np.ndarray:
        """Convert the cell-level wall status into the standard 0/1 maze matrix."""
        maze = np.full((2 * rc + 1, 2 * cc + 1), WALL, dtype=np.uint8)
        for r in range(rc):
            for c in range(cc):
                maze[2 * r + 1, 2 * c + 1] = OPEN
                for d, (dr, dc) in enumerate(DIRECTIONS):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rc and 0 <= nc < cc and not walls[r, c, d]:
                        maze[2 * r + 1 + dr, 2 * c + 1 + dc] = OPEN
        return maze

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
        cell_vector = np.zeros((rc, cc, 5), dtype=bool)
        cell_vector[:, :, 1:] = True  # all walls present initially
        visit = cell_vector[:, :, 0]
        walls = cell_vector[:, :, 1:]

        sr, sc = start_cell
        visit[sr, sc] = True
        frontier: List[Tuple[int, int, int]] = []
        self._push_frontier(frontier, visit, sr, sc, rc, cc)
        self.memory = frontier

        while frontier:
            idx = self.rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            r, c, d = frontier.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = r + dr, c + dc
            if visit[nr, nc]:
                continue
            walls[r, c, d] = False
            walls[nr, nc, OPPOSITE[d]] = False
            visit[nr, nc] = True
            self._push_frontier(frontier, visit, nr, nc, rc, cc)

        base = self._walls_to_matrix(walls, rc, cc)
        full = pad_to_size(base, dims)
        end_pt = connect_endpoints(full, dims, list(start_pt))
        elapsed = time.perf_counter() - began

        self.cell_vector = cell_vector
        self.visit_flags = visit
        self.wall_status = walls
        self.size = dims
        self.start_point = list(start_pt)

        return {
            "maze_matrix": full,
            "generation_time": float(elapsed),
            "start_point": list(start_pt),
            "end_point": end_pt,
        }
