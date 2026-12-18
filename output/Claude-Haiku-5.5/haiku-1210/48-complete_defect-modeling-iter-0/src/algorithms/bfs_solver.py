"""Breadth-first search pathfinder (shortest path on unweighted grids)."""
from collections import deque

import numpy as np

from algorithms.base_solver import BaseSolver, open_neighbors, reconstruct_path


class BFSSolver(BaseSolver):
    """Queue-based BFS that guarantees the shortest path length."""

    algorithm_name = "bfs"

    def _search(self, maze, start, end):
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        visited[start] = True
        parents = {start: None}
        queue = deque([start])
        explored = 0

        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                return True, reconstruct_path(parents, end), explored
            for nb in open_neighbors(maze, node):
                if not visited[nb]:
                    visited[nb] = True
                    parents[nb] = node
                    queue.append(nb)

        return False, [], explored
