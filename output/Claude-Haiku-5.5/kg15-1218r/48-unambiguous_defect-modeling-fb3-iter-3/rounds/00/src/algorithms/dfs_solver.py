"""Depth-first pathfinding using an explicit stack."""

import time

import numpy as np

from .common import (
    NEIGHBOR_OFFSETS,
    PATH_VALUE,
    SearchResult,
    make_search_result,
    prepare_search,
)


class DFSSolver:
    """Find a path with depth-first search.

    The path is valid but not guaranteed to be shortest. Memory use is
    proportional to the frontier of the stack rather than the full search queue.

    Attributes:
        visit_status: uint8 matrix marking expanded cells.
        stack: the DFS stack of coordinates.
    """

    def __init__(self):
        self.visit_status = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end and return a SearchResult."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape
        self.visit_status = np.zeros((rows, cols), dtype=np.uint8)
        self.stack = [start]
        parents = {start: None}
        explored = 0
        found = False

        t0 = time.perf_counter()
        while self.stack:
            node = self.stack.pop()
            r, c = node
            if self.visit_status[r, c]:
                continue
            self.visit_status[r, c] = 1
            explored += 1
            if node == end:
                found = True
                break
            for dr, dc in NEIGHBOR_OFFSETS:
                nr, nc = r + dr, c + dc
                if (0 <= nr < rows and 0 <= nc < cols
                        and grid[nr][nc] == PATH_VALUE
                        and not self.visit_status[nr, nc]):
                    nb = (nr, nc)
                    if nb not in parents:
                        parents[nb] = node
                    self.stack.append(nb)
        elapsed = time.perf_counter() - t0
        return make_search_result(parents, end, found, explored, elapsed)
