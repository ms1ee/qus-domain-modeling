"""Breadth-first-search path finder (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import make_result, open_neighbors, prepare_inputs, reconstruct_path


class BFSSolver:
    """Finds the shortest path using a FIFO queue."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point.

        Returns:
            dict with keys algorithm, found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time, error.
        """
        try:
            grid, start, end = prepare_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return make_result(self.name, False, [], 0, 0.0, str(exc))

        began = time.perf_counter()
        queue = deque([start])
        parent = {start: None}
        explored = 0
        found = False

        while queue:
            current = queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(grid, current):
                if nb not in parent:
                    parent[nb] = current
                    queue.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return make_result(self.name, found, path, explored, elapsed)
