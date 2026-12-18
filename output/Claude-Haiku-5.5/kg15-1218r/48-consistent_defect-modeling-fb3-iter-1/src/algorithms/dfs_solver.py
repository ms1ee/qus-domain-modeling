"""Depth-first search pathfinding."""

import time

import numpy as np

from .common import (
    build_result,
    failure_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


class DFSSolver:
    """Stack-based depth-first search.

    Attributes:
        stack: list of (node, parent) entries used as the DFS stack.
        visited: boolean matrix of visited nodes.

    The returned ``path`` is ordered from start to end, every consecutive pair
    of coordinates is adjacent, and ``visited_order`` lists all nodes in the
    order they were visited during the search.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Returns a dict with keys: found_solution, path (start -> end),
        explored_nodes_count, path_length, search_time, visited_order, error.
        """
        try:
            grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return failure_result(self.algorithm_name, str(exc))

        began = time.perf_counter()
        self.visited = np.zeros(grid.shape, dtype=bool)
        self.stack = [(start, None)]
        parents = {}
        visit_order = []
        found = False

        while self.stack:
            node, parent = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            parents[node] = parent
            visit_order.append([int(node[0]), int(node[1])])
            if node == end:
                found = True
                break
            for neighbour in iter_neighbors(node, grid.shape):
                if grid[neighbour] == 0 and not self.visited[neighbour]:
                    self.stack.append((neighbour, node))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, end) if found else []
        path.reverse()
        result = build_result(self.algorithm_name, path, len(visit_order), elapsed)
        result["visited_order"] = visit_order
        return result
