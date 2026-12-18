"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
from time import perf_counter

from algorithms.common import build_result, neighbors4, prepare_inputs, reconstruct_path


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    The Manhattan heuristic is admissible and consistent on a 4-connected unit
    grid, so the returned path has the same length as BFS.

    Returns dict with found_solution, path ([row, col] list), explored_nodes_count,
    path_length (number of steps) and search_time (seconds).
    Raises ValueError for invalid inputs.
    """
    maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    began = perf_counter()

    counter = itertools.count()  # tie-breaker so heap never compares nodes
    g_cost = {start: 0}
    parent = {start: None}
    h_start = _manhattan(start, end)
    open_heap = [(h_start, h_start, next(counter), start)]
    closed = set()
    explored = 0
    found = False

    while open_heap:
        _, _, _, node = heapq.heappop(open_heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors4(maze, node[0], node[1]):
            if nb in closed:
                continue
            tentative = g_cost[node] + 1
            if nb not in g_cost or tentative < g_cost[nb]:
                g_cost[nb] = tentative
                parent[nb] = node
                h = _manhattan(nb, end)
                heapq.heappush(open_heap, (tentative + h, h, next(counter), nb))

    nodes = reconstruct_path(parent, end) if found else []
    return build_result(found, nodes, explored, perf_counter() - began)
