"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import math
import time

from algorithms.grid_utils import open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two [row, col] cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze, start, end):
    """Find an optimal path from start to end with A*.

    The Manhattan heuristic is consistent on a 4-connected unit-cost grid, so
    the returned path has the same length as the BFS solution.

    Returns:
        dict with found_solution, path (start -> end), explored_nodes_count,
        search_time and visit_order.
    """
    begin = time.perf_counter()
    counter = itertools.count()
    h_start = manhattan(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    visit_order = []
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        visit_order.append(node)
        if node == end:
            found = True
            break
        g = g_score[node]
        for nb in open_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, math.inf):
                g_score[nb] = tentative
                parent[nb] = node
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": len(closed),
        "search_time": time.perf_counter() - begin,
        "visit_order": visit_order,
    }
