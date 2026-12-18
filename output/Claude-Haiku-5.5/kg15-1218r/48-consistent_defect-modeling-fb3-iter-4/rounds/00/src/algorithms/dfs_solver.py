"""Depth-first search pathfinder."""

import time

import numpy as np

from algorithms.common import (endpoint_error, iter_neighbors, make_result,
                               prepare_search, reconstruct_path)


class DFSSolver:
    """Finds a path with an explicit stack and parent links."""

    algorithm_name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Returns:
            dict with found_solution, path (start to end), explored_nodes_count,
            path_length, search_time, error_message and visited_order.

        Raises:
            ValueError: for invalid matrix or endpoint coordinates.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        error = endpoint_error(maze, start, end)
        if error:
            return make_result([], 0, 0.0, error, visited_order=[])

        began = time.perf_counter()
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        parents = {}
        visit_order = []
        stack = [start]
        visited[start] = True
        found = False

        while stack:
            node = stack.pop()  # backtracking happens implicitly via the stack
            visit_order.append([int(node[0]), int(node[1])])
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(node, rows, cols):
                if maze[neighbor] == 0 and not visited[neighbor]:
                    visited[neighbor] = True
                    parents[neighbor] = node
                    stack.append(neighbor)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parents, start, end) if found else []
        message = None if found else "no path exists between start and end"
        return make_result(path, len(visit_order), elapsed, message,
                           visited_order=visit_order)
