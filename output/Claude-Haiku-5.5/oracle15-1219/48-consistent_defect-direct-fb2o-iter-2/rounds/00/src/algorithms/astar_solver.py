"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
from time import perf_counter

from algorithms.grid_utils import (
    build_search_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
)


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path using f = g + h with a consistent heuristic.

    Returns a dict with found_solution, path (start to end), visited_order,
    explored_nodes_count, path_length, search_time, max_frontier_size, error.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = perf_counter()

    counter = itertools.count()
    h_start = _manhattan(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    visited_order = []
    max_frontier = 1
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        visited_order.append(node)
        if node == end:
            found = True
            break
        for neighbour in passable_neighbors(maze, node):
            if neighbour in closed:
                continue
            tentative = g_score[node] + 1
            if neighbour not in g_score or tentative < g_score[neighbour]:
                g_score[neighbour] = tentative
                parent[neighbour] = node
                h_value = _manhattan(neighbour, end)
                heapq.heappush(
                    heap, (tentative + h_value, h_value, next(counter), neighbour)
                )
        if len(heap) > max_frontier:
            max_frontier = len(heap)

    elapsed = perf_counter() - t0
    nodes = reconstruct_path(parent, end) if found else []
    return build_search_result(found, nodes, visited_order, elapsed, max_frontier)
