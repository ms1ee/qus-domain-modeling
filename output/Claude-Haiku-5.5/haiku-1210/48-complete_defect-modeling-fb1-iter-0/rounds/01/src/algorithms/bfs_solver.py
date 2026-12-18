"""Breadth-first search pathfinder returning shortest paths."""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Deque, Dict

import numpy as np

from algorithms._common import SearchResult, make_result, neighbors, prepare_search


class BFSSolver:
    """Queue-based breadth-first search.

    Attributes:
        queue: The BFS frontier queue.
        visited: Boolean matrix of visited cells.
    """

    name = "bfs"

    def __init__(self) -> None:
        self.queue: Deque[Any] = deque()
        self.visited: np.ndarray = np.zeros((0, 0), dtype=bool)

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Find a shortest path from start to end."""
        t0 = time.perf_counter()
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        self.visited = np.zeros(open_mask.shape, dtype=bool)
        self.queue = deque([start])
        self.visited[start] = True
        parent: Dict[Any, Any] = {}
        explored = 0
        found = False
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.queue.append(nb)
        return make_result(found, parent, start, end, explored, t0)
