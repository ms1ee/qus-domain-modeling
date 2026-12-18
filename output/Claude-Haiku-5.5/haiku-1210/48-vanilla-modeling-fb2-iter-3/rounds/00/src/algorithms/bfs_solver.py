"""Breadth-first search pathfinder guaranteeing shortest paths."""

import time
from collections import deque

import numpy as np

from algorithms.common import SearchResult, open_neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Finds the shortest path by expanding the frontier level by level."""

    def __init__(self):
        self.visited_matrix = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        grid, start, end, blocked = prepare_search(maze_matrix, start_point, end_point)
        if blocked is not None:
            return SearchResult([], 0, 0.0, 0, False, blocked)

        began = time.perf_counter()
        self.visited_matrix = np.zeros(grid.shape, dtype=np.uint8)
        self.queue = deque([start])
        self.visited_matrix[start[0], start[1]] = 1
        parent = {start: None}
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(grid, node[0], node[1]):
                if neighbor not in parent:
                    parent[neighbor] = node
                    self.visited_matrix[neighbor[0], neighbor[1]] = 1
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult([], explored, elapsed, 0, False, "no path exists between start and end")
        path = reconstruct_path(parent, end)
        return SearchResult(path, explored, elapsed, len(path), True, "")
