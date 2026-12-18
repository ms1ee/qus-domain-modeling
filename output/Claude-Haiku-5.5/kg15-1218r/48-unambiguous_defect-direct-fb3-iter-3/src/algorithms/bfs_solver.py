"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import make_result, neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Find the shortest path using a FIFO queue."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Return a result dict with found_solution, path, explored_nodes_count,
        path_length and search_time."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        s = (start[0], start[1])
        e = (end[0], end[1])

        t0 = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        visited[s] = True
        queue = deque([s])
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == e:
                found = True
                break
            for nb in neighbors(maze, node[0], node[1]):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    queue.append(nb)
        elapsed = time.perf_counter() - t0

        path = reconstruct_path(parent, s, e) if found else []
        return make_result(self.name, path, explored, elapsed)
