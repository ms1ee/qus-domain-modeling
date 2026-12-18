"""A* pathfinder with a Manhattan-distance heuristic.

On a unit-cost grid the Manhattan heuristic is admissible and consistent,
so the returned path is optimal (same length as BFS).
"""

import heapq
import itertools

import numpy as np

from algorithms.common import check_maze, open_neighbors, reconstruct_path, validate_endpoints


def manhattan(a, b):
    """Manhattan distance between two [row, column] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    Returns (path, explored_nodes_count). The path is a list of (row, col)
    tuples; it is empty when no path exists. Raises ValueError/TypeError on
    invalid input.
    """
    maze = check_maze(maze_matrix)
    start, end = validate_endpoints(maze, start_point, end_point)

    counter = itertools.count()
    best_cost = {start: 0}
    parent = {}
    closed = np.zeros(maze.shape, dtype=bool)
    start_h = manhattan(start, end)
    # Heap entries: (f = g + h, h, insertion order, node)
    heap = [(start_h, start_h, next(counter), start)]
    explored = 0

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if closed[node]:
            continue
        closed[node] = True
        explored += 1
        if node == end:
            return reconstruct_path(parent, start, end), explored
        next_cost = best_cost[node] + 1
        for neighbour in open_neighbors(maze, node):
            if closed[neighbour]:
                continue
            if next_cost < best_cost.get(neighbour, float("inf")):
                best_cost[neighbour] = next_cost
                parent[neighbour] = node
                h_value = manhattan(neighbour, end)
                heapq.heappush(heap, (next_cost + h_value, h_value, next(counter), neighbour))

    return [], explored
