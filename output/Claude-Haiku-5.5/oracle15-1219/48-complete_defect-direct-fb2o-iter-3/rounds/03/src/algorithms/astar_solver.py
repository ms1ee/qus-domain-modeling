"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict, Set

import numpy as np

from algorithms.common import Cell, make_result, open_neighbors, reconstruct_path, validate_query
from config import PATH


def manhattan(a: Cell, b: Cell) -> int:
    """Manhattan distance heuristic (admissible on 4-connected grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path using A* search with a priority queue.

    Priority is f = g + h where g is the steps taken and h the Manhattan
    distance to the goal. With unit step costs and a consistent heuristic,
    the returned path has the same length as BFS.

    Returns:
        Dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    start, end, error = validate_query(maze_matrix, start_point, end_point)
    if error:
        return make_result(False, [], 0, 0.0, error)

    open_mask = np.asarray(maze_matrix) == PATH
    counter = itertools.count()
    heap = [(manhattan(start, end), 0, next(counter), start)]
    g_score = {start: 0}
    parent = {start: None}
    closed: Set[Cell] = set()
    explored = 0
    found = False

    t0 = time.perf_counter()
    while heap:
        _f, g, _tie, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(open_mask, node):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                heapq.heappush(heap, (tentative + manhattan(nb, end), tentative, next(counter), nb))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
