"""Breadth-first search pathfinding (guarantees shortest paths)."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue.

    Attributes:
        visited: boolean matrix of discovered nodes.
        queue: deque of frontier nodes.
    """

    def __init__(self):
        self.visited = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path. Returns a dict with found_solution,
        path, explored_nodes_count, path_length and search_time.

        Raises:
            ValueError / TypeError for invalid inputs.
        """
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(open_mask.shape, dtype=bool)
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
            for neighbour in open_neighbors(open_mask, node):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parents[neighbour] = node
                    self.queue.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
