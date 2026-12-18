"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import (
    build_solver_result,
    manhattan_distance,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path using A* with a priority queue.

    The cost function is f = g + h where g is the number of steps from the
    start and h is the Manhattan distance to the end (admissible on a 4-connected grid).
    Ties on f are broken in favour of smaller h.

    Returns:
        dict with keys success, found_solution, path, explored_nodes_count,
        path_length, search_time and error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_solver_result(False, [], 0, 0.0, str(exc))

    began = time.perf_counter()
    counter = itertools.count()
    closed = np.zeros(maze.shape, dtype=bool)
    g_score = {start: 0}
    parents = {start: None}
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, next(counter), 0, start)]
    explored = 0
    found = False

    while heap:
        _, h_value, _, g_value, node = heapq.heappop(heap)
        if closed[node]:
            continue
        if g_value > g_score.get(node, g_value):
            continue
        closed[node] = True
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(maze, node):
            if closed[neighbour]:
                continue
            tentative = g_value + 1
            if tentative < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = tentative
                parents[neighbour] = node
                h_new = manhattan_distance(neighbour, end)
                heapq.heappush(heap, (tentative + h_new, h_new, next(counter), tentative, neighbour))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return build_solver_result(found, path, explored, elapsed)
