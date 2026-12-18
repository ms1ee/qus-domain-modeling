"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import time

from algorithms.common import build_result, open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two (row, col) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze, start, end):
    """Find an optimal path with A* search.

    The Manhattan heuristic is consistent on a 4-connected unit-cost grid, so
    the first time the goal is expanded the path is optimal. Ties on f are
    broken in favour of smaller h.

    Returns:
        dict with found_solution, path (list of (row, col) tuples),
        explored_nodes_count (closed nodes), path_length and search_time.
    """
    begin = time.perf_counter()
    g_score = {start: 0}
    parent = {}
    closed = set()
    counter = 0
    h_start = manhattan(start, end)
    heap = [(h_start, h_start, counter, start)]
    found = False

    while heap:
        _, _, _, current = heapq.heappop(heap)
        if current in closed:
            continue
        closed.add(current)
        if current == end:
            found = True
            break
        for neighbor in open_neighbors(maze, current):
            if neighbor in closed:
                continue
            tentative = g_score[current] + 1
            if tentative < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative
                parent[neighbor] = current
                h = manhattan(neighbor, end)
                counter += 1
                heapq.heappush(heap, (tentative + h, h, counter, neighbor))

    explored = len(closed)
    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - begin)
