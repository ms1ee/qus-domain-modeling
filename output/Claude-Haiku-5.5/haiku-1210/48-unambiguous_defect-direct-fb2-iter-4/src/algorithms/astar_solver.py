"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict

from algorithms.grid_utils import (
    Point,
    build_search_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a: Point, b: Point) -> int:
    """Manhattan distance heuristic (admissible and consistent on grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal shortest path with A*.

    Returns a dict with found_solution, path, explored_nodes_count,
    search_time and path_length (number of steps).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    counter = itertools.count()
    g_cost = {start: 0}
    parents = {start: None}
    closed = set()
    # heap entries: (f = g + h, -g, tie-breaker, node)
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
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
        g_here = g_cost[node]
        for nb in open_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g_here + 1
            if tentative < g_cost.get(nb, float("inf")):
                g_cost[nb] = tentative
                parents[nb] = node
                heapq.heappush(
                    heap,
                    (tentative + manhattan_distance(nb, end), -tentative, next(counter), nb),
                )

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return build_search_result(found, path, explored, elapsed)
