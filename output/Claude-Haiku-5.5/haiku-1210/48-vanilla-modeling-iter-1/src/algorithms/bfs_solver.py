"""Breadth-first search pathfinding that guarantees the shortest path."""

import time
from collections import deque

import numpy as np

from utils.grid import check_search_inputs, neighbors, open_list, reconstruct_path


class BFSSolver:
    """Finds a shortest path (in steps) using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path. Returns a dict with path and statistics."""
        start, end = check_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        open_grid = open_list(maze_matrix)
        visited = np.zeros(maze_matrix.shape, dtype=bool)
        visited[start] = True
        parent = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_grid, node[0], node[1]):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    self.queue.append(nb)

        self.visited_matrix = visited
        path = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - began
        return {
            "found_solution": found,
            "path": path,
            "explored_nodes_count": explored,
            "search_time": elapsed,
            "path_length": len(path),
            "algorithm": self.algorithm_name,
        }
