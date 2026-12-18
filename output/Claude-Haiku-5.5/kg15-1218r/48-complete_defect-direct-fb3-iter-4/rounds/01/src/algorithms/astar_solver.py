"""A* pathfinder using the Manhattan-distance heuristic.

The heuristic is consistent on a 4-connected unit-cost grid, so the
returned path is optimal (same length as BFS).
Explored nodes = nodes expanded (closed) before the end is reached.
"""

import heapq
import time

from maze_validator import get_open_neighbors

from .search_common import make_result, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two (row, col) cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    began = time.perf_counter()
    grid, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error is not None:
        return make_result(False, [], 0, 0.0, error)

    counter = 0
    # heap entries: (f = g + h, -g, tie-breaker, node)
    open_heap = [(manhattan_distance(start, end), 0, counter, start)]
    best_g = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0
    found = False

    while open_heap:
        _f, neg_g, _tie, node = heapq.heappop(open_heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        g_cost = -neg_g
        for neighbor in get_open_neighbors(grid, node):
            if neighbor in closed:
                continue
            new_g = g_cost + 1
            if neighbor not in best_g or new_g < best_g[neighbor]:
                best_g[neighbor] = new_g
                parents[neighbor] = node
                counter += 1
                heapq.heappush(
                    open_heap,
                    (new_g + manhattan_distance(neighbor, end), -new_g, counter, neighbor),
                )

    path = reconstruct_path(parents, end) if found else []
    elapsed = time.perf_counter() - began
    return make_result(found, path, explored, elapsed)
