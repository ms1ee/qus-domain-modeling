"""A* pathfinder with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    coerce_maze,
    validate_search_endpoints,
    open_neighbors,
    reconstruct_path,
    make_search_result,
)


def manhattan_distance(a, b):
    """Manhattan distance between two (row, column) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path with A* search.

    Uses cost g (steps from start) plus the admissible, consistent Manhattan
    heuristic h, so the returned path length equals the BFS shortest length.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length
        (number of steps) and search_time.
    """
    began = time.perf_counter()
    maze = coerce_maze(maze_matrix)
    start, end = validate_search_endpoints(maze, start_point, end_point)
    rows, cols = maze.shape
    grid = maze.tolist()

    start_node = (start[0], start[1])
    end_node = (end[0], end[1])
    g_score = {start_node: 0}
    parent = {start_node: None}
    counter = itertools.count()
    h_start = manhattan_distance(start_node, end_node)
    heap = [(h_start, h_start, next(counter), start_node)]
    closed = set()
    explored = 0
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end_node:
            found = True
            break
        g_here = g_score[node]
        for nb in open_neighbors(node, grid, rows, cols):
            if nb in closed:
                continue
            tentative = g_here + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                h = manhattan_distance(nb, end_node)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    path = reconstruct_path(parent, end_node) if found else []
    return make_search_result(found, path, explored, time.perf_counter() - began)
