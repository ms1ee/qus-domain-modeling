"""Breadth-first search pathfinding (guarantees shortest path)."""

import time
from collections import deque

import numpy as np

from .common import (
    build_result,
    failure_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


class BFSSolver:
    """Queue-based breadth-first search.

    Attributes:
        queue: FIFO queue (deque) of frontier nodes.
        visited: boolean matrix of visited nodes.
    """

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start to end.

        Returns a dict with keys: found_solution, path (end -> start),
        explored_nodes_count, path_length, search_time, error.
        """
        try:
            grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return failure_result(self.algorithm_name, str(exc))

        began = time.perf_counter()
        self.visited = np.zeros(grid.shape, dtype=bool)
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
            for neighbour in iter_neighbors(node, grid.shape):
                if grid[neighbour] == 0 and not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parents[neighbour] = node
                    self.queue.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.algorithm_name, path, explored, elapsed)
