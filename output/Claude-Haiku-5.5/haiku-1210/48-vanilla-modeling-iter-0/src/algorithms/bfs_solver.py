"""Breadth-first search solver (guaranteed shortest path)."""

import time
from collections import deque

from algorithms.common import (build_result, open_neighbors, prepare_search,
                               reconstruct_path, to_open_map)


class BFSSolver:
    """Queue-based breadth-first search that returns a shortest path."""

    algorithm_name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        open_map = to_open_map(grid)

        began = time.perf_counter()
        parent = {start: None}
        queue = deque([start])
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(open_map, node[0], node[1]):
                if neighbour not in parent:
                    parent[neighbour] = node
                    queue.append(neighbour)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return build_result(self.algorithm_name, found, path, explored, elapsed)
