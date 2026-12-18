"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import make_result, passable_neighbors, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Return the Manhattan distance between two (row, col) coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search.

    The Manhattan heuristic is consistent on 4-directional unit-cost grids,
    so the returned path is optimal (same length as BFS).

    Args:
        maze_matrix: 2-D matrix of 0 (passage) and 1 (wall).
        start_point: [row, column] starting coordinate.
        end_point: [row, column] target coordinate.

    Returns:
        dict: found_solution, path, explored_nodes_count, path_length
        (number of coordinates on the path), search_time (seconds).

    Raises:
        ValueError: If the inputs are invalid.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    counter = itertools.count()  # tie-breaker keeps heap ordering stable
    open_heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0

    while open_heap:
        _, g_current, _, node = heapq.heappop(open_heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            break
        for neighbor in passable_neighbors(grid, node[0], node[1]):
            if neighbor in closed:
                continue
            tentative_g = g_current + 1
            if tentative_g < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative_g
                parents[neighbor] = node
                f_score = tentative_g + manhattan_distance(neighbor, end)
                heapq.heappush(open_heap, (f_score, tentative_g, next(counter), neighbor))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, start, end)
    return make_result(path, explored, elapsed)
