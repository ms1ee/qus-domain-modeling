"""Depth-first search pathfinding."""

import time

from algorithms._common import build_result, iter_neighbors, reconstruct_path, validate_endpoints


class DFSSolver:
    """Finds a path using stack-based depth-first search with backtracking.

    Dead ends are backtracked by popping the stack; parent links allow the
    discovered path to be reconstructed. The path is valid but not necessarily
    the shortest one.
    """

    algorithm_name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        maze, start, end = validate_endpoints(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()

        stack = [start]
        parents = {start: None}
        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_neighbors(maze, node):
                if nb not in parents:
                    parents[nb] = node
                    stack.append(nb)

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parents, end) if found else []
        return build_result(self.algorithm_name, found, path, explored, elapsed)
