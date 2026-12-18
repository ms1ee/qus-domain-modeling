"""Depth-first search pathfinder."""

import time

import numpy as np

from algorithms.common import build_search_result, open_neighbors, reconstruct_path


class DFSSolver:
    """Finds a path using depth-first search with an explicit stack.

    Attributes:
        stack: the search stack (kept for inspection after solving).
        visited: boolean visit-status matrix from the last search.
    """

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with path, nodes_explored, search_time, path_length, found."""
        maze = maze_matrix
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))

        began = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        self.stack = [start]
        visited[start] = True
        explored = 0
        found = False

        while self.stack:
            current = self.stack.pop()
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(maze, current):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = current
                    self.stack.append(nb)

        self.visited = visited
        path = reconstruct_path(parent, start, end) if found else []
        elapsed = time.perf_counter() - began
        return build_search_result(path, explored, elapsed)
