"""Breadth-first search pathfinding guaranteeing the shortest path."""

import time
from collections import deque

from algorithms.common import (
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visit_status = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point.

        Returns:
            dict with found_solution, path (end -> start), path_length,
            explored_nodes_count, search_time, visit_order, error.
        """
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, 0.0, [], error=str(exc))

        rows, cols = maze.shape
        grid = maze.tolist()
        visited = [[False] * cols for _ in range(rows)]
        parents = {}
        visit_order = []
        explored = 0
        found = False

        began = time.perf_counter()
        self.queue = deque([start])
        visited[start[0]][start[1]] = True
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            visit_order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for n_row, n_col in open_neighbors(grid, node[0], node[1]):
                if not visited[n_row][n_col]:
                    visited[n_row][n_col] = True
                    parents[(n_row, n_col)] = node
                    self.queue.append((n_row, n_col))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return build_search_result(found, path, explored, elapsed, visit_order)
