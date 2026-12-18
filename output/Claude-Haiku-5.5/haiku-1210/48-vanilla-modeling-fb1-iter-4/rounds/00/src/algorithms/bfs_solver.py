"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms._common import build_result, iter_neighbors, reconstruct_path, validate_endpoints


class BFSSolver:
    """Finds a shortest path using queue-based breadth-first search."""

    algorithm_name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        maze, start, end = validate_endpoints(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()

        queue = deque([start])
        parents = {start: None}
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_neighbors(maze, node):
                if nb not in parents:
                    parents[nb] = node
                    queue.append(nb)

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.algorithm_name, found, path, explored, elapsed)
