"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque

import numpy as np

from algorithms.grid_utils import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)


class BFSSolver:
    """Find the shortest path with queue-based breadth-first search.

    Attributes:
        visited: boolean visit matrix of the last search.
        queue: collections.deque used during the last search.
    """

    def __init__(self):
        self.visited = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time.

        Raises:
            ValueError: when the inputs are invalid.
        """
        maze, start, end, errors = check_search_inputs(maze_matrix, start_point, end_point)
        if errors:
            raise ValueError("; ".join(errors))

        began = time.perf_counter()
        self.visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        self.queue = deque([start])
        self.visited[start] = True
        explored = 0
        found = False

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, *current):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parent[neighbour] = current
                    self.queue.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return build_search_result(found, path, explored, elapsed)
