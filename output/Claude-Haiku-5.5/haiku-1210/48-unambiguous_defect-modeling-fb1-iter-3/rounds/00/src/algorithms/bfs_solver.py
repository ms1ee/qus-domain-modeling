"""Breadth-first search pathfinding (shortest path on unweighted grids)."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict, Deque

import numpy as np

from utils.grid_utils import (
    build_search_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


class BFSSolver:
    """Queue-based breadth-first search that guarantees a shortest path."""

    def __init__(self) -> None:
        self.queue: Deque = deque()
        self.visited = None

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for the shortest path. Returns a standard search result dictionary."""
        started = time.perf_counter()
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, time.perf_counter() - started, error=str(exc))

        self.visited = np.zeros(maze.shape, dtype=bool)
        self.visited[start] = True
        self.queue = deque([start])
        parents = {start: None}
        explored = 0
        found = False
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parents[nb] = node
                    self.queue.append(nb)

        path = reconstruct_path(parents, end) if found else []
        return build_search_result(found, path, explored, time.perf_counter() - started)
