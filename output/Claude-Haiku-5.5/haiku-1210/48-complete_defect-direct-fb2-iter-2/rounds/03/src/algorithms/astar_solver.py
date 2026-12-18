"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import make_search_result, open_neighbors, prepare_search, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two [row, column] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Search for an optimal path with A*.

    Priority is ``f = g + h`` where ``g`` is the true step count and ``h`` the
    Manhattan distance to the end (admissible and consistent on 4-connected
    grids, so the returned path is optimal). Ties are broken by smaller ``h``.

    Returns:
        dict with ``found_solution``, ``path`` (optimal list of [row, col]),
        ``explored_nodes_count``, ``path_length`` and ``search_time``.

    Raises:
        ValueError: for invalid maze or endpoint inputs.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    counter = itertools.count()
    g_score = {start: 0}
    parent = {}
    closed = set()
    h0 = manhattan(start, end)
    heap = [(h0, h0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, _, _, cur = heapq.heappop(heap)
        if cur in closed:
            continue
        closed.add(cur)
        explored += 1
        if cur == end:
            found = True
            break
        for nb in open_neighbors(maze, cur[0], cur[1]):
            if nb in closed:
                continue
            tentative = g_score[cur] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = cur
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, explored, elapsed)
