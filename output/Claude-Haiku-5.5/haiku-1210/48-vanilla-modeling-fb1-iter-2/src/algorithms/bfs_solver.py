"""Breadth-first search path finding (shortest path on unweighted grids)."""

from collections import deque
from time import perf_counter

import numpy as np

from .common import make_search_result, passable_neighbors, prepare_search_inputs, reconstruct_path


class BFSSolver:
    """Finds a shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with path, nodes_explored, search_time, path_length, found."""
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        visited[start] = True
        parents = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in passable_neighbors(maze, node):
                if not visited[nb]:
                    visited[nb] = True
                    parents[nb] = node
                    self.queue.append(nb)
        elapsed = perf_counter() - began
        self.visited = visited
        path = reconstruct_path(parents, end) if found else []
        return make_search_result(path, explored, elapsed)
