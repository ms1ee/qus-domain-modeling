"""A* pathfinder with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (error_result, make_result, open_neighbors,
                               prepare_search, reconstruct_path)


def manhattan(a, b):
    """Manhattan distance heuristic between two [row, col] nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path from start to end with A*.

    The Manhattan heuristic is consistent for unit-cost 4-connected moves,
    so the first time the goal is expanded the path is optimal.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and message.
    """
    ok, msg, grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    if not ok:
        return error_result(msg)

    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    h0 = manhattan(start, end)
    heap = [(h0, h0, next(counter), start)]
    closed = set()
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
        g = g_score[node]
        for nb in open_neighbors(grid, node):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    message = "Optimal path found" if found else "No path exists between start and end"
    return make_result(path, explored, elapsed, message)
