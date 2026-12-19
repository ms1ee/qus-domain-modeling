"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.common import (
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with an explicit stack (depth-first search).

    Attributes:
        visited: boolean matrix of visited nodes.
        stack: list used as the DFS stack; popping implements backtracking.
    """

    def __init__(self):
        self.visited = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path. Returns a dict with found_solution, path,
        explored_nodes_count, path_length and search_time.

        Raises:
            ValueError / TypeError for invalid inputs.
        """
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(open_mask.shape, dtype=bool)
        self.visited[start] = True
        self.stack = [start]
        parents = {start: None}
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(open_mask, node):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parents[neighbour] = node
                    self.stack.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
