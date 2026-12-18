"""Breadth-first search pathfinder guaranteeing shortest paths."""

import time
from collections import deque

import numpy as np

from .grid_utils import build_result, open_neighbors, reconstruct_path


class BFSSolver:
    """Find a shortest path using a FIFO queue.

    Attributes:
        visited: boolean matrix of discovered nodes.
        queue: the BFS frontier deque.
    """

    def __init__(self):
        self.visited = None
        self.queue = deque()

    def solve(self, maze_matrix, start, end):
        """Search from ``start`` to ``end``; inputs must already be validated."""
        mask = maze_matrix == 0
        height, width = mask.shape
        self.visited = np.zeros((height, width), dtype=bool)
        parent = {}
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
            for neighbour in open_neighbors(mask, node):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parent[neighbour] = node
                    self.queue.append(neighbour)
        elapsed = time.perf_counter() - began

        nodes = reconstruct_path(parent, start, end) if found else []
        return build_result(found, nodes, explored, elapsed)
