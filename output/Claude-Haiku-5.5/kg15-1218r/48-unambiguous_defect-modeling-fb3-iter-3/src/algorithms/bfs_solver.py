"""Breadth-first pathfinding using a FIFO queue; returns shortest paths."""

import time
from collections import deque

import numpy as np

from .common import (
    NEIGHBOR_OFFSETS,
    PATH_VALUE,
    SearchResult,
    make_search_result,
    prepare_search,
)


class BFSSolver:
    """Find a shortest path (in steps) with breadth-first search.

    Attributes:
        visit_status: uint8 matrix marking discovered cells.
        queue: the BFS queue of coordinates.
    """

    def __init__(self):
        self.visit_status = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end and return a SearchResult."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape
        self.visit_status = np.zeros((rows, cols), dtype=np.uint8)
        self.queue = deque([start])
        self.visit_status[start[0], start[1]] = 1
        parents = {start: None}
        explored = 0
        found = False

        t0 = time.perf_counter()
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            r, c = node
            for dr, dc in NEIGHBOR_OFFSETS:
                nr, nc = r + dr, c + dc
                if (0 <= nr < rows and 0 <= nc < cols
                        and grid[nr][nc] == PATH_VALUE
                        and not self.visit_status[nr, nc]):
                    self.visit_status[nr, nc] = 1
                    nb = (nr, nc)
                    parents[nb] = node
                    self.queue.append(nb)
        elapsed = time.perf_counter() - t0
        return make_search_result(parents, end, found, explored, elapsed)
