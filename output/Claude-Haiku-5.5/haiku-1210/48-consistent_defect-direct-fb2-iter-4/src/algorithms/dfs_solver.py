"""Depth-first search pathfinding."""

import time
from typing import Any, Dict

from algorithms.common import (
    build_result,
    check_endpoints,
    ensure_maze_array,
    get_neighbors,
    reconstruct_path,
)


class DFSSolver:
    """Find a path with an explicit stack; parent links enable backtracking."""

    name = "dfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for a path.

        ``path`` is ordered from start to end and every consecutive pair of
        coordinates is a unit step. ``visit_order`` lists every explored node
        in the order it was visited. Raises ValueError for invalid inputs.
        """
        arr = ensure_maze_array(maze_matrix)
        start, end = check_endpoints(arr, start_point, end_point)
        s_node = (start[0], start[1])
        e_node = (end[0], end[1])

        t0 = time.perf_counter()
        stack = [s_node]
        parent = {s_node: None}
        discovered = {s_node}
        visit_order = []
        explored = 0
        found = False

        while stack:
            node = stack.pop()
            explored += 1
            visit_order.append([node[0], node[1]])
            if node == e_node:
                found = True
                break
            for nb in get_neighbors(arr, node[0], node[1]):
                if nb not in discovered:
                    discovered.add(nb)
                    parent[nb] = node
                    stack.append(nb)

        elapsed = time.perf_counter() - t0
        path = list(reversed(reconstruct_path(parent, e_node))) if found else []
        return build_result(found, path, explored, elapsed, visit_order)
