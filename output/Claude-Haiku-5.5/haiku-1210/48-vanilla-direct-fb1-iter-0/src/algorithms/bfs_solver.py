"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

import time
from collections import deque
from typing import Any, Dict

from algorithms.search_common import make_search_result, prepare_search
from utils.grid import open_neighbors, reconstruct_path


class BFSSolver:
    """Expands the frontier level by level, guaranteeing the shortest path."""

    name = "bfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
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
            for nb in open_neighbors(maze_matrix, node[0], node[1]):
                if nb not in parent:
                    parent[nb] = node
                    queue.append(nb)
        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, end) if found else []
        return make_search_result(path, explored, elapsed)
