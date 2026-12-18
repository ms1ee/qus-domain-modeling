"""Breadth-first search pathfinding; guarantees the shortest path."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Optional

import numpy as np

from algorithms.common import (
    SolveResult,
    open_neighbors,
    prepare_search,
    reconstruct_path,
    to_coordinate_list,
)


class BFSSolver:
    """Find the shortest path with breadth-first search.

    Attributes:
        algorithm_name: Identifier "bfs".
        visit_status: Boolean matrix of discovered nodes from the last search.
        queue: Frontier queue (deque) of the last search.
    """

    algorithm_name = "bfs"

    def __init__(self) -> None:
        self.visit_status: Optional[np.ndarray] = None
        self.queue: Deque = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SolveResult:
        """Search for the shortest path from start_point to end_point.

        Raises:
            ValueError: If the maze or the points are invalid.
        """
        mask, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)

        began = time.perf_counter()
        visited = np.zeros((rows, cols), dtype=bool)
        self.visit_status = visited
        parent = {}
        self.queue = deque([start])
        visited[start] = True

        explored = 0
        found = False
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(mask, node[0], node[1]):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    self.queue.append(nb)

        elapsed = time.perf_counter() - began
        if not found:
            return SolveResult([], explored, elapsed, 0, False)

        path = reconstruct_path(parent, start, end)
        return SolveResult(to_coordinate_list(path), explored, elapsed, len(path), True)
