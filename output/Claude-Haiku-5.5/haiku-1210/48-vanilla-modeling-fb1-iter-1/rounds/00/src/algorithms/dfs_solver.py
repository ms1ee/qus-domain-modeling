"""Depth-first search pathfinding with stack-based backtracking."""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import SolveResult, make_result, validate_endpoints
from utils.grid import coerce_binary_maze, open_neighbors


class DFSSolver:
    """Finds a path with depth-first search (not necessarily the shortest)."""

    def __init__(self) -> None:
        self.stack: List[Tuple[int, int]] = []
        self.visited: Optional[np.ndarray] = None

    def solve(self, maze_matrix, start_point, end_point) -> SolveResult:
        """Search for a path from start_point to end_point.

        Raises:
            ValueError: on invalid maze, out-of-bounds or wall endpoints.
        """
        maze = coerce_binary_maze(maze_matrix)
        start, end = validate_endpoints(maze, start_point, end_point)
        open_mask = maze == 0

        began = time.perf_counter()
        self.visited = np.zeros(maze.shape, dtype=bool)
        parent: Dict[Tuple[int, int], Optional[Tuple[int, int]]] = {start: None}
        self.visited[start] = True
        self.stack = [start]

        explored = 0
        found = False
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(open_mask, node[0], node[1]):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.stack.append(nb)

        elapsed = time.perf_counter() - began
        return make_result(found, parent, end, explored, elapsed)
