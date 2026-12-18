"""Depth-first search path finder."""

import time
from typing import Dict

from algorithms.common import (
    build_search_result,
    passable_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


class DFSSolver:
    """Stack-based depth-first search with parent pointers for backtracking."""

    algorithm_name = "dfs"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, object]:
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        grid = maze.tolist()
        rows, cols = maze.shape

        began = time.perf_counter()
        stack = [start]
        parent = {start: None}
        visited = {start}
        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in passable_neighbors(grid, rows, cols, node):
                if nb not in visited:
                    visited.add(nb)
                    parent[nb] = node
                    stack.append(nb)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return build_search_result(self.algorithm_name, found, path, explored, elapsed)
