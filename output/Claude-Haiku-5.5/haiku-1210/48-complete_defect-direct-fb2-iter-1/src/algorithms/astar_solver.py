"""A* path finding with a Manhattan distance heuristic."""

import heapq
import time
from typing import Any, Dict

from algorithms.search_utils import (
    iter_open_neighbors,
    make_result,
    manhattan,
    open_mask,
    reconstruct_path,
    to_point,
)


def solve_astar(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path using A* search.

    Uses unit step costs and the admissible, consistent Manhattan heuristic, so
    the returned path has the same length as the BFS shortest path. Ties on the
    f-value are broken in favour of the node closer to the goal.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    open_grid = open_mask(maze_matrix)

    began = time.perf_counter()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    counter = 0
    h_start = manhattan(start, end)
    heap = [(h_start, h_start, counter, start)]
    explored = 0
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        tentative = g_score[node] + 1
        for nb in iter_open_neighbors(node, open_grid):
            if nb in closed:
                continue
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = manhattan(nb, end)
                counter += 1
                heapq.heappush(heap, (tentative + h_nb, h_nb, counter, nb))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
