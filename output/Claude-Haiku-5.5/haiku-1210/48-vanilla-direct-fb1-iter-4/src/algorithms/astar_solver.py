"""A* pathfinding with a Manhattan distance heuristic.

Uses a binary heap ordered by f = g + h, with h as a tie-breaker (nodes closer
to the goal first). With unit step costs and an admissible, consistent
heuristic, the returned path is optimal and has the same length as BFS.
"""

import heapq
import time

from algorithms._common import (
    iter_open_neighbors,
    make_result,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    Returns a dict with found_solution, path (list of [row, col]),
    explored_nodes_count (nodes closed/expanded), path_length (number of
    coordinates on the path), search_time (seconds) and error.
    """
    began = time.perf_counter()
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_result(False, [], 0, time.perf_counter() - began, str(exc))

    grid = passable.tolist()
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, start)]
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    found = False

    while heap:
        _f, _h, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        if node == end:
            found = True
            break
        g = g_score[node]
        for nb in iter_open_neighbors(grid, node[0], node[1]):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parents[nb] = node
                h_nb = manhattan_distance(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, nb))

    elapsed = time.perf_counter() - began
    explored = len(closed)
    if not found:
        return make_result(False, [], explored, elapsed, "no path exists between start_point and end_point")
    path = reconstruct_path(parents, start, end)
    return make_result(True, path, explored, elapsed)
