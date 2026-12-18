"""A* pathfinder using a priority queue and the Manhattan heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    make_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
    to_grid,
)


def _manhattan(node, goal):
    """Manhattan distance heuristic (admissible and consistent on a unit-cost grid)."""
    return abs(node[0] - goal[0]) + abs(node[1] - goal[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path from start_point to end_point using A*.

    Returns a dict with keys: found_solution, path (end -> start ordered list of
    [row, col]), explored_nodes_count, path_length, search_time, visit_order
    (nodes in expansion order).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    grid = to_grid(maze)

    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    expansion_order = []
    h_start = _manhattan(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        expansion_order.append([node[0], node[1]])
        if node == end:
            found = True
            break
        for nb in passable_neighbors(grid, node):
            if nb in closed:
                continue
            tentative = g_score[node] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h = _manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, len(closed), elapsed, expansion_order)
