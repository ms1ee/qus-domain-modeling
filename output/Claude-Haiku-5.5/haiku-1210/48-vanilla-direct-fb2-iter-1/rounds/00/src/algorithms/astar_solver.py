"""A* pathfinder with Manhattan-distance heuristic.

With unit step costs on a 4-connected grid the Manhattan distance is admissible
and consistent, so A* returns an optimal path (same length as BFS) while
typically expanding fewer nodes.
"""
import heapq
import itertools
from time import perf_counter

from algorithms.common import (
    build_error_result,
    build_result,
    open_neighbors,
    prepare_solver_inputs,
    reconstruct_path,
)


def manhattan_distance(cell, target):
    """Manhattan distance heuristic between two [row, col] cells."""
    return abs(cell[0] - target[0]) + abs(cell[1] - target[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    Returns a dict with found_solution, path ([row, col] list), explored_nodes_count,
    path_length (number of moves), search_time (seconds) and error (None or message).
    """
    try:
        maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return build_error_result("astar", str(exc))

    began = perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    heap = [(manhattan_distance(start, end), manhattan_distance(start, end), next(counter), start)]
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
        for neighbor in open_neighbors(maze, node[0], node[1]):
            tentative = g_score[node] + 1
            if neighbor in closed:
                continue
            if neighbor not in g_score or tentative < g_score[neighbor]:
                g_score[neighbor] = tentative
                parent[neighbor] = node
                h_value = manhattan_distance(neighbor, end)
                heapq.heappush(
                    heap, (tentative + h_value, h_value, next(counter), neighbor)
                )
    elapsed = perf_counter() - began

    if not found:
        return build_result("astar", False, [], explored, elapsed)
    path = reconstruct_path(parent, end)
    return build_result("astar", True, path, explored, elapsed)
