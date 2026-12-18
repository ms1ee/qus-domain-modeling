"""Depth-first search solver."""

import time

from algorithms.common import (build_result, open_neighbors, prepare_search,
                               reconstruct_path, to_open_map)


class DFSSolver:
    """Stack-based depth-first search with parent tracking and backtracking.

    The returned path is valid and continuous but not necessarily the shortest.
    """

    algorithm_name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        open_map = to_open_map(grid)

        began = time.perf_counter()
        parent = {start: None}
        stack = [start]
        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(open_map, node[0], node[1]):
                if neighbour not in parent:
                    parent[neighbour] = node
                    stack.append(neighbour)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return build_result(self.algorithm_name, found, path, explored, elapsed)
