"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import time

from algorithms._common import build_path, make_result, open_neighbors, prepare_search


def heuristic(a, b):
    """Manhattan distance between two [row, column] nodes (admissible and consistent on grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal shortest path using A* search.

    Returns:
        dict: found_solution, path ([row, col] list), explored_nodes_count,
        path_length, search_time (seconds).

    Raises:
        ValueError: On invalid maze or endpoints.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    start_h = heuristic(start, end)
    counter = 0
    heap = [(start_h, start_h, counter, start)]
    explored = 0
    found = False

    while heap:
        _f, _h, _cnt, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        base = g_score[node]
        for nb in open_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = base + 1
            known = g_score.get(nb)
            if known is None or tentative < known:
                g_score[nb] = tentative
                parents[nb] = node
                counter += 1
                h = heuristic(nb, end)
                heapq.heappush(heap, (tentative + h, h, counter, nb))

    elapsed = time.perf_counter() - began
    path = build_path(parents, start, end) if found else []
    return make_result(found, path, explored, elapsed)
