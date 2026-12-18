"""Depth-first search pathfinder."""

import time

import numpy as np

from algorithms.common import build_result, neighbors, prepare_search_inputs, reconstruct_path


class DFSSolver:
    """Finds a path with a stack-based depth-first search."""

    algorithm_name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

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
        stack = [start]
        visited[start] = True
        explored = 0
        found = False

        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(grid, node):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    stack.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_result(found, path, explored, elapsed)
