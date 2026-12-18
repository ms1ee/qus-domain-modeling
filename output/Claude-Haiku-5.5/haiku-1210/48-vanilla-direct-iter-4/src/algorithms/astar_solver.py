"""A* search solver with Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.grid_utils import open_neighbors, reconstruct_path


def manhattan_distance(a, b):
    """Return the Manhattan distance between two [row, col] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze, start, end):
    """Find an optimal shortest path from start to end using A*.

    The Manhattan heuristic is consistent for unit-cost grid moves, so the
    first time the end node is expanded the path is optimal (same length as BFS).

    Args:
        maze: Validated uint8 maze matrix (0 path, 1 wall).
        start: (row, col) start point, already validated as open.
        end: (row, col) end point, already validated as open.

    Returns:
        dict: found_solution (bool), path (list of (row, col) tuples, empty if not found),
              explored_nodes_count (int), search_time (float seconds).
    """
    began = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    heap = [(manhattan_distance(start, end), next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, _, node = heapq.heappop(heap)
        if node in closed:
            continue  # stale heap entry
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        next_g = g_score[node] + 1
        for neighbour in open_neighbors(maze, node):
            if neighbour in closed:
                continue
            if next_g < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = next_g
                parent[neighbour] = node
                f_value = next_g + manhattan_distance(neighbour, end)
                heapq.heappush(heap, (f_value, next(counter), neighbour))

    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "search_time": time.perf_counter() - began,
    }
