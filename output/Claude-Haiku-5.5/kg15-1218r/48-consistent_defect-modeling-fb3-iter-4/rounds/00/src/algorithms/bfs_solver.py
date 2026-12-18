"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import (endpoint_error, iter_neighbors, make_result,
                               prepare_search, reconstruct_path)


class BFSSolver:
    """Finds a shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start to end.

        Returns:
            dict with found_solution, path (start to end), explored_nodes_count,
            path_length, search_time and error_message.

        Raises:
            ValueError: for invalid matrix or endpoint coordinates.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        error = endpoint_error(maze, start, end)
        if error:
            return make_result([], 0, 0.0, error)

        began = time.perf_counter()
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        visited[start] = True
        parents = {}
        queue = deque([start])
        explored = 0
        found = False

        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(node, rows, cols):
                if maze[neighbor] == 0 and not visited[neighbor]:
                    visited[neighbor] = True
                    parents[neighbor] = node
                    queue.append(neighbor)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, start, end) if found else []
        message = None if found else "no path exists between start and end"
        return make_result(path, explored, elapsed, message)
