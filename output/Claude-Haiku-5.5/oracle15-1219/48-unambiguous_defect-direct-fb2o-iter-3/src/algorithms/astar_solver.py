"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import as_point, build_result, open_neighbors, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two [row, col] nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*. The heuristic is admissible and consistent, so the path is optimal."""
    maze = np.asarray(maze_matrix, dtype=np.uint8)
    start = as_point(start_point)
    end = as_point(end_point)

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {}
    closed = set()
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    explored = 0
    found = False
    while heap:
        _f, g_cur, _tie, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(maze, node[0], node[1]):
            if neighbour in closed:
                continue
            new_g = g_cur + 1
            if new_g < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = new_g
                parent[neighbour] = node
                heapq.heappush(
                    heap,
                    (new_g + manhattan_distance(neighbour, end), new_g, next(counter), neighbour),
                )
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(path, explored, elapsed)
