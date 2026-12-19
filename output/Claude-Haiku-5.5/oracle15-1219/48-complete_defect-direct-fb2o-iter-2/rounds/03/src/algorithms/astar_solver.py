"""A* pathfinder using the Manhattan distance heuristic."""

import heapq
import time

from algorithms.grid_utils import (
    make_result,
    manhattan,
    open_neighbors,
    path_to_list,
    prepare_search,
    reconstruct_path,
)

ALGORITHM_NAME = "astar"


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search with a Manhattan heuristic.

    The heuristic is consistent on a unit-cost 4-connected grid, so the first
    time the goal is popped the path is optimal (same length as BFS).

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    began = time.perf_counter()
    maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error is not None:
        return make_result(ALGORITHM_NAME, False, [], 0, 0.0, error)

    g_cost = {start: 0}
    parents = {start: None}
    closed = set()
    counter = 0
    heap = [(manhattan(start, end), 0, counter, start)]
    explored = 0
    found = False

    while heap:
        _f, g, _tie, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(maze, node):
            if neighbour in closed:
                continue
            new_g = g + 1
            if new_g < g_cost.get(neighbour, float("inf")):
                g_cost[neighbour] = new_g
                parents[neighbour] = node
                counter += 1
                heapq.heappush(
                    heap,
                    (new_g + manhattan(neighbour, end), new_g, counter, neighbour),
                )

    elapsed = time.perf_counter() - began
    if found:
        path = reconstruct_path(parents, end)
        return make_result(ALGORITHM_NAME, True, path_to_list(path), explored, elapsed)
    return make_result(
        ALGORITHM_NAME, False, [], explored, elapsed,
        "no path exists from start_point to end_point",
    )
