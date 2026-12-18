"""A* pathfinder with Manhattan-distance heuristic (optimal for unit costs)."""

import heapq
import itertools
from time import perf_counter

from algorithms.search_utils import (
    make_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search.

    The Manhattan heuristic is consistent on 4-connected grids with unit
    costs, so the returned path has the same length as BFS.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, algorithm and error.
    """
    t0 = perf_counter()
    info, err = prepare_search_inputs(maze_matrix, start_point, end_point)
    if err:
        return make_result("astar", False, [], 0, perf_counter() - t0, err)

    grid = info["grid"]
    start = info["start"]
    end = info["end"]

    counter = itertools.count()
    h0 = manhattan_distance(start, end)
    heap = [(h0, h0, next(counter), start)]
    g_cost = {start: 0}
    parent = {start: None}
    closed = set()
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
        next_g = g_cost[node] + 1
        for nb in open_neighbors(grid, node):
            if nb in closed:
                continue
            if next_g < g_cost.get(nb, float("inf")):
                g_cost[nb] = next_g
                parent[nb] = node
                h = manhattan_distance(nb, end)
                heapq.heappush(heap, (next_g + h, h, next(counter), nb))

    elapsed = perf_counter() - t0
    if not found:
        return make_result("astar", False, [], explored, elapsed, "no path found")
    path = reconstruct_path(parent, start, end)
    return make_result("astar", True, path, explored, elapsed)
