"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict

from algorithms.common import build_result, neighbors, prepare_search, reconstruct_path


def manhattan_distance(a, b) -> int:
    """Manhattan distance between two [row, column] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path with A* search.

    The priority of a node is ``f = g + h`` where ``g`` is the true cost from
    the start and ``h`` is the Manhattan distance to the end. With unit step
    costs on a four-neighbour grid this heuristic is admissible and consistent,
    so the returned path has the same length as the BFS path.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time (seconds) and error (None on success).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    counter = itertools.count()
    open_heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0
    found = False
    while open_heap:
        _, g_val, _, node = heapq.heappop(open_heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g_val + 1
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parents[nb] = node
                f_val = tentative + manhattan_distance(nb, end)
                heapq.heappush(open_heap, (f_val, tentative, next(counter), nb))
    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parents, end) if found else []
    return build_result(found, path, explored, elapsed)
