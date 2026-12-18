"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import open_neighbors, reconstruct_path, to_point


def manhattan_distance(a, b):
    """Manhattan distance between two (row, column) tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    Returns a dict with keys: found_solution, path, explored_nodes_count,
    path_length, search_time. The Manhattan heuristic is consistent on a
    4-connected unit-cost grid, so the returned path is optimal.
    """
    grid = np.asarray(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")

    began = time.perf_counter()
    counter = itertools.count()
    g_scores = {start: 0}
    parents = {start: None}
    closed = set()
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, next(counter), start)]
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
        for neighbour in open_neighbors(grid, node):
            if neighbour in closed:
                continue
            tentative = g_scores[node] + 1
            if tentative < g_scores.get(neighbour, float("inf")):
                g_scores[neighbour] = tentative
                parents[neighbour] = node
                h_value = manhattan_distance(neighbour, end)
                heapq.heappush(heap, (tentative + h_value, h_value, next(counter), neighbour))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
    }
