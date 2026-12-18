"""Depth-first search pathfinder."""

import time
from typing import Any, Dict

from algorithms.search_common import make_search_result, prepare_search
from utils.grid import open_neighbors, reconstruct_path


class DFSSolver:
    """Finds a path with an explicit stack; parents allow backtracking to the start."""

    name = "dfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        parent = {start: None}
        visited = {start}
        stack = [start]
        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze_matrix, node[0], node[1]):
                if nb not in visited:
                    visited.add(nb)
                    parent[nb] = node
                    stack.append(nb)
        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, end) if found else []
        return make_search_result(path, explored, elapsed)
