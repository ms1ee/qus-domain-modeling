"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    check_solver_inputs,
    error_solver_result,
    make_solver_result,
    passable_neighbors,
    reconstruct_path,
)

ALGORITHM = "astar"


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search.

    The Manhattan heuristic is admissible and consistent on 4-connected unit-cost
    grids, so the returned path is optimal (same length as BFS).

    Returns:
        dict with found_solution, path ([row, col] list), explored_nodes_count,
        path_length (number of steps), search_time, error.
    """
    try:
        maze, start, end = check_solver_inputs(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return error_solver_result(ALGORITHM, str(exc))

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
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
        g_node = g_score[node]
        for nb in passable_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g_node + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = manhattan_distance(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_solver_result(ALGORITHM, found, path, explored, elapsed)
