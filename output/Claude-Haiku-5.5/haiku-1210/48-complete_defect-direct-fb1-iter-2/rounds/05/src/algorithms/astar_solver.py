"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms._common import failure_result, make_result, prepare_search, reconstruct_path
from utils.coords import Point, neighbors

ALGORITHM_NAME = "astar"


def manhattan_distance(a: Point, b: Point) -> int:
    """Manhattan distance heuristic (admissible and consistent on a grid with unit costs)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point) -> dict:
    """Find an optimal path with A* search.

    Priority is (f = g + h, h, insertion order); the h tie-break favours nodes
    closer to the goal and reduces the number of expanded nodes.

    Returns:
        dict with found_solution, path ([row, col] list), path_length,
        explored_nodes_count, search_time, algorithm and error.
    """
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return failure_result(ALGORITHM_NAME, str(exc))

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _f, _h, _c, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(node, passable.shape):
            if not passable[nb] or nb in closed:
                continue
            tentative = g_score[node] + 1
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parent[nb] = node
                h = manhattan_distance(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_result(ALGORITHM_NAME, found, path, explored, elapsed)
