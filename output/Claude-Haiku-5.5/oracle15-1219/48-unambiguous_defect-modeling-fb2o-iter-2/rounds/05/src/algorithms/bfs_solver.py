"""Breadth-first search pathfinder (shortest path on unweighted grids)."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Deque, Optional, Tuple

import numpy as np

from maze_common import Coord, neighbors, prepare_search, reconstruct_path
from models import SearchResult


class BFSSolver:
    """Queue-based BFS; guarantees the shortest path in number of steps."""

    def __init__(self) -> None:
        self.visited_matrix: Optional[np.ndarray] = None
        self.queue: Deque[Coord] = deque()

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search from start to end. Raises ValueError on invalid input."""
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)

        began = time.perf_counter()
        visited = np.zeros(grid.shape, dtype=bool)
        parent: dict = {}
        queue: Deque[Coord] = deque([start])
        visited[start] = True
        self.visited_matrix = visited
        self.queue = queue

        explored = 0
        found = False
        while queue:
            node: Tuple[int, int] = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(grid, node):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    queue.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=float(elapsed),
            path_length=len(path),
            found=found,
        )
