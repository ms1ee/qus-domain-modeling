"""Depth-first-search path finder."""

import time

from algorithms.common import make_result, open_neighbors, prepare_inputs, reconstruct_path


class DFSSolver:
    """Finds a path using an explicit stack (depth-first search)."""

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict with keys algorithm, found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time, error.
        """
        try:
            grid, start, end = prepare_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return make_result(self.name, False, [], 0, 0.0, str(exc))

        began = time.perf_counter()
        stack = [start]
        parent = {start: None}
        visited = {start}
        explored = 0
        found = False

        while stack:
            current = stack.pop()          # backtracking happens via the stack
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(grid, current):
                if nb not in visited:
                    visited.add(nb)
                    parent[nb] = current
                    stack.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return make_result(self.name, found, path, explored, elapsed)
