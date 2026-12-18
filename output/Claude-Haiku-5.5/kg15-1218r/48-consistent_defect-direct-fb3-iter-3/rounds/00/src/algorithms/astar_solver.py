"""A* pathfinder with Manhattan-distance heuristic."""

import heapq
import itertools
import time

from .common import build_path, open_mask, open_neighbors, path_to_list, to_point


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path from start to end using A*.

    The Manhattan distance is an admissible and consistent heuristic on a
    4-connected unit-cost grid, so the returned path has the same length as
    BFS. The returned path runs from end to start. explored_nodes_count counts
    nodes expanded (taken from the priority queue and closed).

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length
        (number of steps) and search_time (seconds).
    """
    began = time.perf_counter()
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    grid = open_mask(maze_matrix)

    counter = itertools.count()
    h_start = _manhattan(start, end)
    # Heap entries: (f, h, g, tie_breaker, node)
    heap = [(h_start, h_start, 0, next(counter), start)]
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0
    found = False

    while heap:
        _, h_node, g_node, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(grid, node):
            if nb in closed:
                continue
            tentative = g_node + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parents[nb] = node
                h_nb = _manhattan(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, tentative, next(counter), nb))

    elapsed = time.perf_counter() - began
    if found:
        path = build_path(parents, end)
        return {
            "found_solution": True,
            "path": path_to_list(path),
            "explored_nodes_count": explored,
            "path_length": len(path) - 1,
            "search_time": elapsed,
        }
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": explored,
        "path_length": 0,
        "search_time": elapsed,
    }
