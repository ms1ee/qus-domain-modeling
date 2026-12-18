"""Breadth-first search path solver guaranteeing shortest paths."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    SearchResult,
    build_result,
    iter_open_neighbors,
    prepare_search,
)


class BFSSolver:
    """Finds the shortest path (in steps) using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self) -> None:
        self.queue: deque = deque()
        self.visited: np.ndarray = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        self.visited = np.zeros(maze.shape, dtype=np.uint8)
        self.queue = deque([start])
        self.visited[start] = 1
        parent = {}
        explored = 0
        found = False

        t0 = time.perf_counter()
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_open_neighbors(maze, node):
                if not self.visited[nb]:
                    self.visited[nb] = 1
                    parent[nb] = node
                    self.queue.append(nb)
        elapsed = time.perf_counter() - t0
        return build_result(found, parent, start, end, explored, elapsed)
