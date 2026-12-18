"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import iter_neighbors, prepare_search, reconstruct_path, to_coordinate_list
from config import PATH_VALUE


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    The Manhattan heuristic is admissible and consistent on a unit-cost grid,
    so the returned path has the same length as BFS.

    Returns:
        dict with keys: algorithm, found_solution, path (start->end optimal
        path), visit_order (nodes expanded in order), explored_nodes_count,
        path_length, search_time.

    Raises:
        TypeError / ValueError for invalid maze or points.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    shape = maze.shape

    begin = time.perf_counter()
    counter = itertools.count()
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, next(counter), start)]  # (f, h, tie-breaker, node)
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    visit_order = []
    found = False

    while heap:
        _, _, _, current = heapq.heappop(heap)
        if current in closed:
            continue
        closed.add(current)
        visit_order.append(current)
        if current == end:
            found = True
            break
        for neighbor in iter_neighbors(current[0], current[1], shape):
            if maze[neighbor] != PATH_VALUE or neighbor in closed:
                continue
            tentative = g_score[current] + 1
            if tentative < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative
                parents[neighbor] = current
                h_val = manhattan_distance(neighbor, end)
                heapq.heappush(heap, (tentative + h_val, h_val, next(counter), neighbor))

    elapsed = time.perf_counter() - begin
    path = reconstruct_path(parents, end) if found else []

    return {
        "algorithm": "astar",
        "found_solution": found,
        "path": to_coordinate_list(path),
        "visit_order": to_coordinate_list(visit_order),
        "explored_nodes_count": len(closed),
        "path_length": len(path),
        "search_time": elapsed,
    }
