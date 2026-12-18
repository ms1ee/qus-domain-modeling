"""Depth-first search path solver."""

import time

import numpy as np

from algorithms.search_utils import (
    build_result,
    failure_result,
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with an explicit stack; backtracking happens by popping.

    Attributes:
        name: algorithm name.
        visited: boolean matrix of visited cells from the last solve call.
    """

    def __init__(self):
        self.name = "DFS"
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path, explored_nodes_count,
        path_length, search_time and error."""
        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(self.name, error)

        open_mask = (maze == 0).tolist()
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        parents = {start: None}
        stack = [start]
        explored = 0
        found = False

        began = time.perf_counter()
        while stack:
            current = stack.pop()
            if visited[current]:
                continue
            visited[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in iter_open_neighbors(open_mask, current):
                if neighbor not in parents:
                    parents[neighbor] = current
                    stack.append(neighbor)
        elapsed = time.perf_counter() - began

        self.visited = visited
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.name, path, explored, elapsed)
