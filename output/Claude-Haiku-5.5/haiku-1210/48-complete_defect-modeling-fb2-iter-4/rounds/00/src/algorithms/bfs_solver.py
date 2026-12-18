"""Breadth-first search path finder (shortest path on unweighted grids)."""

import time
from collections import deque
from typing import Dict

from algorithms.common import (
    build_search_result,
    passable_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


class BFSSolver:
    """Queue-based breadth-first search that guarantees the shortest path."""

    algorithm_name = "bfs"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, object]:
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape

        began = time.perf_counter()
        queue = deque([start])
        parent = {start: None}
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in passable_neighbors(grid, rows, cols, node):
                if nb not in parent:
                    parent[nb] = node
                    queue.append(nb)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return build_search_result(self.algorithm_name, found, path, explored, elapsed)
