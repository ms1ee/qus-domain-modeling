"""Depth-first search pathfinder using an explicit stack with backtracking."""

import time

import numpy as np

from algorithms.common import SearchResult, open_neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Finds a path with depth-first search.

    The stack holds (node, predecessor) pairs. Dead ends are abandoned by
    popping earlier entries (backtracking). The path is rebuilt from the
    predecessor map. DFS does not guarantee the shortest path.
    """

    def __init__(self):
        self.visited_matrix = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        grid, start, end, blocked = prepare_search(maze_matrix, start_point, end_point)
        if blocked is not None:
            return SearchResult([], 0, 0.0, 0, False, blocked)

        began = time.perf_counter()
        self.visited_matrix = np.zeros(grid.shape, dtype=np.uint8)
        self.stack = [(start, None)]
        parent = {}
        explored = 0
        found = False

        while self.stack:
            node, previous = self.stack.pop()
            row, col = node
            if self.visited_matrix[row, col]:
                continue
            self.visited_matrix[row, col] = 1
            parent[node] = previous
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(grid, row, col):
                if not self.visited_matrix[neighbor[0], neighbor[1]]:
                    self.stack.append((neighbor, node))

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult([], explored, elapsed, 0, False, "no path exists between start and end")
        path = reconstruct_path(parent, end)
        return SearchResult(path, explored, elapsed, len(path), True, "")
