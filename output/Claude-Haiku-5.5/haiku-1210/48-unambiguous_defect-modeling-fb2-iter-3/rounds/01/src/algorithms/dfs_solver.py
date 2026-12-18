"""Depth-first search pathfinding using an explicit stack."""

import time

import numpy as np

from utils.grid_utils import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with depth-first search.

    Attributes:
        stack: The search stack (populated during solve).
        visited: Boolean visit-status matrix (populated during solve).
    """

    name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict: found_solution, path, explored_nodes_count, path_length,
                  search_time, error.
        """
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, 0.0, str(exc))

        began = time.perf_counter()
        self.visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        target = (end[0], end[1])
        self.stack = [(start[0], start[1])]
        self.visited[start[0], start[1]] = True
        explored = 0
        found = False
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == target:
                found = True
                break
            for nb in open_neighbors(maze, node[0], node[1]):
                if not self.visited[nb[0], nb[1]]:
                    self.visited[nb[0], nb[1]] = True
                    parent[nb] = node
                    self.stack.append(nb)
        elapsed = time.perf_counter() - began

        if not found:
            return build_search_result(False, [], explored, elapsed,
                                       "no path exists between start_point and end_point")
        path = reconstruct_path(parent, start, end)
        return build_search_result(True, path, explored, elapsed)
