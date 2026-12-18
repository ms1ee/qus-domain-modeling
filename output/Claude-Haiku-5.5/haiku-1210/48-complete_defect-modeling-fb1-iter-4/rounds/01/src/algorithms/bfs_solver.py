"""Breadth-first search pathfinder guaranteeing shortest paths."""

import time
from collections import deque

import numpy as np

from algorithms.common import build_result, neighbors, prepare_search_inputs, reconstruct_path


class BFSSolver:
    """Finds the shortest path with a queue-based breadth-first search."""

    algorithm_name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape
        began = time.perf_counter()

        visited = np.zeros((rows, cols), dtype=bool)
        parent = {start: None}
        queue = deque([start])
        visited[start] = True
        explored = 0
        found = False

        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(grid, node):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    queue.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_result(found, path, explored, elapsed)
