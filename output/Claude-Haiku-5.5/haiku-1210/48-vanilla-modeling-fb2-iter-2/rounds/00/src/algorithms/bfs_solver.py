"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import (
    failure_result,
    iter_neighbors,
    make_result,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = set()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point."""
        open_mask, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(self.algorithm_name, error)

        began = time.perf_counter()
        self.queue = deque([start])
        parent = {start: None}
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(open_mask, node):
                if neighbor not in parent:
                    parent[neighbor] = node
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - began
        self.visited = set(parent)
        path = reconstruct_path(parent, end) if found else []
        return make_result(self.algorithm_name, found, path, explored, elapsed)
