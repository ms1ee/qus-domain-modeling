"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict, Tuple

from algorithms.common import (
    build_result,
    check_endpoints,
    ensure_maze_array,
    get_neighbors,
    reconstruct_path,
)

Point = Tuple[int, int]


def manhattan(a: Point, b: Point) -> int:
    """Manhattan distance, an admissible and consistent heuristic on grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Find an optimal path using f = g + h with a priority queue."""

    name = "astar"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for an optimal path.

        ``path`` is ordered from end to start. ``visit_order`` lists the nodes
        expanded (closed) in order. Raises ValueError for invalid inputs.
        """
        arr = ensure_maze_array(maze_matrix)
        start, end = check_endpoints(arr, start_point, end_point)
        s_node = (start[0], start[1])
        e_node = (end[0], end[1])

        t0 = time.perf_counter()
        counter = itertools.count()
        g_score = {s_node: 0}
        parent = {s_node: None}
        closed = set()
        h_start = manhattan(s_node, e_node)
        heap = [(h_start, h_start, next(counter), s_node)]
        visit_order = []
        explored = 0
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            visit_order.append([node[0], node[1]])
            if node == e_node:
                found = True
                break
            for nb in get_neighbors(arr, node[0], node[1]):
                if nb in closed:
                    continue
                tentative = g_score[node] + 1
                if nb not in g_score or tentative < g_score[nb]:
                    g_score[nb] = tentative
                    parent[nb] = node
                    h_val = manhattan(nb, e_node)
                    heapq.heappush(heap, (tentative + h_val, h_val, next(counter), nb))

        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parent, e_node) if found else []
        return build_result(found, path, explored, elapsed, visit_order)
