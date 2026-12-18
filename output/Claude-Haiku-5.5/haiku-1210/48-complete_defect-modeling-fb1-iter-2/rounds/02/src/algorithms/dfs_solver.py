"""Depth-first search pathfinder."""

import time

import numpy as np

from algorithms.common import (
    make_result,
    open_neighbors,
    parse_search_inputs,
    reconstruct_path,
)


class DFSSolver:
    """Find a path with an iterative depth-first search using a stack.

    The returned path is the DFS tree path, which is valid but not
    necessarily the shortest.

    Attributes:
        stack: list used as the DFS stack during the last search.
        visited: numpy bool matrix of visited cells during the last search.
    """

    name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        matrix, start, end = parse_search_inputs(maze_matrix, start_point, end_point)
        self.visited = np.zeros(matrix.shape, dtype=bool)
        parent = {start: None}
        self.visited[start] = True
        self.stack = [start]
        explored = 0
        found = False

        began = time.perf_counter()
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(matrix, node):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    parent[nb] = node
                    self.stack.append(nb)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
