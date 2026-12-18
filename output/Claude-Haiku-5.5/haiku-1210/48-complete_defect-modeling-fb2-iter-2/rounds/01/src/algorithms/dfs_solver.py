"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.base_solver import (
    SearchResult,
    reconstruct_path,
    to_coordinate_list,
    validate_search_inputs,
)
from maze_validator import iter_open_neighbors


class DFSSolver:
    """Finds a path with an explicit stack and parent-based backtracking.

    Attributes:
        stack: explicit stack of coordinates waiting to be expanded.
        visited: boolean matrix of visited cells.
    """

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        rows, cols = grid.shape
        self.visited = np.zeros((rows, cols), dtype=bool)
        parents = {start: None}
        self.stack = [start]
        explored = 0
        found = False

        began = time.perf_counter()
        while self.stack:
            node = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_open_neighbors(grid, node[0], node[1]):
                if not self.visited[neighbor] and neighbor not in parents:
                    parents[neighbor] = node
                    self.stack.append(neighbor)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=to_coordinate_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
