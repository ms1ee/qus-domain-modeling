"""A* pathfinding with a Manhattan-distance heuristic.

The Manhattan heuristic is consistent on a unit-cost four-neighbour grid, so the
first time a node is expanded its cost is optimal and the returned path is
optimal (same length as BFS).
"""

import heapq
import itertools
import time

from algorithms.common import (
    make_result,
    manhattan,
    open_neighbors,
    prepare_solver_input,
    reconstruct_path,
)


def solve_astar(maze_matrix, start_point, end_point) -> dict:
    """Find an optimal path from start to end using A* search.

    Returns:
        dict with found_solution, path ([row, col] list from start to end),
        explored_nodes_count, path_length, search_time, visited_order, error.
    """
    maze, start, end = prepare_solver_input(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    counter = itertools.count()
    open_heap = [(manhattan(start, end), 0, next(counter), start)]
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    visit_order = []
    found = False

    while open_heap:
        _, g_cost, _, cell = heapq.heappop(open_heap)
        if cell in closed:
            continue
        closed.add(cell)
        visit_order.append(cell)
        if cell == end:
            found = True
            break
        for nb in open_neighbors(maze, cell):
            if nb in closed:
                continue
            tentative = g_cost + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parents[nb] = cell
                f_cost = tentative + manhattan(nb, end)
                heapq.heappush(open_heap, (f_cost, tentative, next(counter), nb))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, start, end) if found else []
    return make_result(found, path, len(visit_order), elapsed, visit_order)
