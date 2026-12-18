"""Depth-first pathfinding using an explicit stack."""

import time

from utils.grid import (make_search_result, open_neighbors, prepare_solver_inputs,
                        reconstruct_path)


class DFSSolver:
    """Finds a path with depth-first search. Fast and memory-light, not shortest."""

    def __init__(self):
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time and error.
        """
        arr, start, end, error = prepare_solver_inputs(maze_matrix, start_point, end_point)
        if error:
            return make_search_result(False, [], 0, 0.0, error=error)

        began = time.perf_counter()
        parent = {start: None}
        visited = {start}
        self.stack = [start]
        explored = 0
        found = False
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(arr, node):
                if neighbor not in visited:
                    visited.add(neighbor)
                    parent[neighbor] = node
                    self.stack.append(neighbor)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_search_result(found, path, explored, elapsed)
