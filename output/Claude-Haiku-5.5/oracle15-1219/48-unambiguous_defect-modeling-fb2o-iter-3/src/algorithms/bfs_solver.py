"""Breadth-first search pathfinder (shortest path on unit-cost grids)."""
from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, Optional

import numpy as np

from algorithms.base import Coord, SearchResult, neighbors, reconstruct_path


class BFSSolver:
    """Finds the shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self) -> None:
        self.visited: Optional[np.ndarray] = None
        self.queue: Deque[Coord] = deque()
        self.parent: Dict[Coord, Optional[Coord]] = {}

    def solve(self, maze_matrix: np.ndarray, start_point: Coord, end_point: Coord) -> SearchResult:
        began = time.perf_counter()
        self.visited = np.zeros(maze_matrix.shape, dtype=bool)
        self.visited[start_point] = True
        self.queue = deque([start_point])
        self.parent = {start_point: None}
        explored = 0

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end_point:
                break
            for nb in neighbors(maze_matrix, current):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    self.parent[nb] = current
                    self.queue.append(nb)

        elapsed = time.perf_counter() - began
        if not self.visited[end_point]:
            return SearchResult([], explored, elapsed, 0, False)
        path = reconstruct_path(self.parent, start_point, end_point)
        return SearchResult(path, explored, elapsed, len(path) - 1, True)
