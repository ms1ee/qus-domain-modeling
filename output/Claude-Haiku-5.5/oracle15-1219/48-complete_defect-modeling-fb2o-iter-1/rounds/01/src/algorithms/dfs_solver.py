"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.search_common import (
    build_search_result,
    get_open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Stack-based depth-first search that records parent links for the path.

    Attributes:
        stack: the DFS stack of (node, parent) entries (backtracking is implicit
            because nodes are popped and explored depth first).
        visited: boolean visit-status matrix.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path; returns path, explored count, time and length."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(maze.shape, dtype=bool)
        parents = {}
        self.stack = [(start, None)]
        explored = 0
        found = False

        while self.stack:
            node, parent = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            explored += 1
            parents[node] = parent
            if node == end:
                found = True
                break
            for neighbor in get_open_neighbors(maze, node):
                if not self.visited[neighbor]:
                    self.stack.append((neighbor, node))

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - began
        return build_search_result(path, explored, elapsed)
