"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.grid_utils import (
    PATH_VALUE,
    build_search_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def manhattan_distance(first, second):
    """Manhattan distance between two [row, col] points (admissible and consistent on grids)."""
    return abs(first[0] - second[0]) + abs(first[1] - second[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal shortest path using A* search.

    The heap is ordered by (f = g + h, h, insertion order) so that ties prefer
    nodes closer to the goal, which keeps the explored node count small.

    Returns:
        dict with algorithm, found_solution, path, explored_nodes_count,
        path_length, search_time and error.

    Raises:
        TypeError / ValueError for invalid maze or points.
    """
    grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    counter = itertools.count()
    start_h = manhattan_distance(start, end)
    heap = [(start_h, start_h, next(counter), 0, start)]
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    explored = 0
    found = False

    while heap:
        _, _, _, g_cost, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in iter_neighbors(grid.shape, node):
            if neighbor in closed or grid[neighbor] != PATH_VALUE:
                continue
            tentative_g = g_cost + 1
            if tentative_g < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative_g
                parent[neighbor] = node
                h_cost = manhattan_distance(neighbor, end)
                heapq.heappush(heap, (tentative_g + h_cost, h_cost, next(counter), tentative_g, neighbor))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return build_search_result("astar", found, path, explored, elapsed)
