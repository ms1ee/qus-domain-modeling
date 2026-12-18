"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""

import time
from collections import deque

import numpy as np

from algorithms.base_solver import (
    SearchResult,
    reconstruct_path,
    to_coordinate_list,
    validate_search_inputs,
)
from maze_validator import iter_open_neighbors


class BFSSolver:
    """Finds the shortest path using a FIFO queue.

    Attributes:
        queue: deque of frontier coordinates.
        visited: boolean matrix of visited cells.
    """

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        rows, cols = grid.shape
        self.visited = np.zeros((rows, cols), dtype=bool)
        parents = {start: None}
        self.queue = deque([start])
        self.visited[start] = True
        explored = 0
        found = False

        began = time.perf_counter()
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_open_neighbors(grid, node[0], node[1]):
                if not self.visited[neighbor]:
                    self.visited[neighbor] = True
                    parents[neighbor] = node
                    self.queue.append(neighbor)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=to_coordinate_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
