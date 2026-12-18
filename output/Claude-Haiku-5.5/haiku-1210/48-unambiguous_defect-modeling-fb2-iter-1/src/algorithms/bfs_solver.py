"""Breadth-first search path solver: guarantees the shortest path."""

from collections import deque

from .base_solver import BaseSolver
from .common import open_neighbors, reconstruct_path


class BFSSolver(BaseSolver):
    """Finds the shortest path (unit step costs) using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()

    def _search(self, grid, start, end):
        parents = {start: None}
        self.queue = deque([start])
        explored = 0
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                return reconstruct_path(parents, end), explored
            for neighbour in open_neighbors(grid, node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    self.queue.append(neighbour)
        return None, explored
