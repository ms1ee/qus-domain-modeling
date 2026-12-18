"""Breadth-first search pathfinding (guarantees the shortest path)."""

import time
from collections import deque
from typing import Deque, Dict, Optional

import numpy as np

from .common import (
    Point,
    SearchResult,
    open_grid,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Expands the search frontier level by level using a FIFO queue."""

    name = "bfs"

    def __init__(self) -> None:
        self.queue: Deque[Point] = deque()
        self.visited: Optional[np.ndarray] = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = open_grid(maze_matrix)
        rows, cols = np.shape(maze_matrix)
        self.visited = np.zeros((rows, cols), dtype=bool)
        self.visited[start] = True
        self.queue = deque([start])
        parent: Dict[Point, Point] = {}
        explored = 0
        found = start == end

        began = time.perf_counter()
        while self.queue and not found:
            current = self.queue.popleft()
            explored += 1
            for neighbor in open_neighbors(grid, current):
                if not self.visited[neighbor]:
                    self.visited[neighbor] = True
                    parent[neighbor] = current
                    if neighbor == end:
                        found = True
                        explored += 0
                        break
                    self.queue.append(neighbor)
            if found:
                break
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, start, end) if found else []
        if found and start == end:
            path = [[start[0], start[1]]]
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
