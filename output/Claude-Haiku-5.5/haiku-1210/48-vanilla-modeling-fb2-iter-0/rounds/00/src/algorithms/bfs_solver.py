"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import build_search_result, open_neighbors, reconstruct_path


class BFSSolver:
    """Finds the shortest path using breadth-first search with a queue.

    Attributes:
        queue: the search queue (kept for inspection after solving).
        visited: boolean visit-status matrix from the last search.
    """

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with path, nodes_explored, search_time, path_length, found."""
        maze = maze_matrix
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))

        began = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        self.queue = deque([start])
        visited[start] = True
        explored = 0
        found = start == end

        while self.queue and not found:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(maze, current):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = current
                    self.queue.append(nb)
                    if nb == end:
                        # end reached by expansion; count it when dequeued
                        pass

        if found and start == end:
            explored = 1

        self.visited = visited
        path = reconstruct_path(parent, start, end) if found or end in parent else []
        if path and path[-1] != end:
            path = []
        elapsed = time.perf_counter() - began
        return build_search_result(path, explored, elapsed)
