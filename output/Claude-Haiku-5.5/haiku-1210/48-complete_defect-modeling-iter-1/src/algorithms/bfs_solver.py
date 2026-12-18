"""Breadth-first search maze solver (shortest path for unit-cost grids)."""

from collections import deque

import numpy as np

from algorithms.base_solver import BaseSolver, reconstruct_path
from maze_validator import open_neighbors


class BFSSolver(BaseSolver):
    """Finds a shortest path using a queue-based breadth-first search."""

    name = "bfs"

    def _search(self, maze, start, end):
        visited = np.zeros(maze.shape, dtype=bool)
        visited[start] = True
        parent = {start: None}
        queue = deque([start])
        explored = 0

        while queue:
            current = queue.popleft()
            explored += 1
            if current == end:
                return reconstruct_path(parent, end), explored
            for neighbor in open_neighbors(maze, current):
                if not visited[neighbor]:
                    visited[neighbor] = True
                    parent[neighbor] = current
                    queue.append(neighbor)

        return [], explored
