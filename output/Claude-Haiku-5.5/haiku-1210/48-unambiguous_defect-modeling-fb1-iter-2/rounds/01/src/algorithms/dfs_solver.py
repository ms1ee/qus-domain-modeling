"""Depth-first search pathfinder using an explicit stack."""

import time

import numpy as np

from maze_utils import (build_search_result, open_neighbors,
                        prepare_search_inputs, reconstruct_path)


class DFSSolver:
    """Finds a path with depth-first search.

    Low memory and fast for single-path scenarios, but the path is not
    guaranteed to be the shortest.
    """

    ALGORITHM_NAME = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path. Returns the standard search result dictionary."""
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        self.stack = [start]
        self.visited[start] = True
        explored = 0
        found = False

        while self.stack:
            current = self.stack.pop()
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current[0], current[1]):
                if not self.visited[neighbor]:
                    self.visited[neighbor] = True
                    parent[neighbor] = current
                    self.stack.append(neighbor)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return build_search_result(found, path, explored, elapsed)
