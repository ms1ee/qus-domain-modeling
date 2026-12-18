"""Depth-first search pathfinding."""

from __future__ import annotations

import time

import numpy as np

from algorithms.grid_utils import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)


class DFSSolver:
    """Find a path with stack-based depth-first search.

    The path found is valid but not necessarily the shortest. Memory usage is
    low because only the frontier stack and visit matrix are kept.

    Attributes:
        visited: boolean visit matrix of the last search.
        stack: DFS stack of the last search.
    """

    def __init__(self):
        self.visited = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path.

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
            for neighbour in open_neighbors(maze, *current):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parent[neighbour] = current
                    self.stack.append(neighbour)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return build_search_result(found, path, explored, elapsed)
