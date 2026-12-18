"""Depth-first search pathfinder."""

import time

import numpy as np

from .grid_utils import build_result, open_neighbors, reconstruct_path


class DFSSolver:
    """Find a path using an explicit stack with backtracking.

    Attributes:
        visited: boolean matrix of discovered nodes.
        stack: the DFS stack used during the last search.
    """

    def __init__(self):
        self.visited = None
        self.stack = []

    def solve(self, maze_matrix, start, end):
        """Search from ``start`` to ``end``; inputs must already be validated."""
        mask = maze_matrix == 0
        height, width = mask.shape
        self.visited = np.zeros((height, width), dtype=bool)
        parent = {}
        self.stack = [start]
        self.visited[start] = True

        explored = 0
        found = False
        began = time.perf_counter()
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(mask, node):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parent[neighbour] = node
                    self.stack.append(neighbour)
        elapsed = time.perf_counter() - began

        nodes = reconstruct_path(parent, start, end) if found else []
        return build_result(found, nodes, explored, elapsed)
