"""Depth-first search pathfinding."""

import time

from algorithms.common import (
    failure_result,
    iter_neighbors,
    make_result,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with an explicit stack; parent links provide backtracking."""

    algorithm_name = "dfs"

    def __init__(self):
        self.visit_status = None
        self.search_path = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns a dict with found_solution, path, explored_nodes_count,
        path_length, search_time and error.
        """
        open_mask, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(self.algorithm_name, error)

        began = time.perf_counter()
        visited = open_mask.copy() * False
        parent = {start: None}
        stack = [start]
        visited[start] = True
        explored = 0
        found = False

        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(open_mask, node):
                if not visited[neighbor]:
                    visited[neighbor] = True
                    parent[neighbor] = node
                    stack.append(neighbor)

        elapsed = time.perf_counter() - began
        self.visit_status = visited
        self.search_path = reconstruct_path(parent, end) if found else []
        return make_result(
            self.algorithm_name, found, self.search_path, explored, elapsed
        )
