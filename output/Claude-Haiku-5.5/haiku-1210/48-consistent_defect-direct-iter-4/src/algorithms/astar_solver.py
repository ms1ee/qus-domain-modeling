"""A* pathfinding with Manhattan distance heuristic."""

import heapq
import time

from algorithms.grid import (
    blocked_endpoint_error,
    iter_neighbors,
    make_search_result,
    prepare_search,
    reconstruct_path,
)
from config import PATH_VALUE


def manhattan(a, b):
    """Manhattan distance heuristic between two cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    Returns:
        dict with found_solution, path (start to end), explored_nodes_count
        (nodes expanded from the open heap), path_length, search_time and error.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    error = blocked_endpoint_error(grid, start, end)
    if error:
        return make_search_result(False, [], 0, 0.0, error)

    start_t = (start[0], start[1])
    end_t = (end[0], end[1])
    h_start = manhattan(start_t, end_t)
    # Heap entries: (f, h, counter, g, node). Ties prefer smaller h, then FIFO.
    counter = 0
    heap = [(h_start, h_start, counter, 0, start_t)]
    g_score = {start_t: 0}
    parent = {start_t: None}
    closed = set()
    explored = 0
    found = False

    while heap:
        _, _, _, g_cost, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end_t:
            found = True
            break
        for n_row, n_col in iter_neighbors(node[0], node[1], grid.shape):
            nxt = (n_row, n_col)
            if grid[n_row, n_col] != PATH_VALUE or nxt in closed:
                continue
            new_g = g_cost + 1
            if new_g < g_score.get(nxt, float("inf")):
                g_score[nxt] = new_g
                parent[nxt] = node
                h_val = manhattan(nxt, end_t)
                counter += 1
                heapq.heappush(heap, (new_g + h_val, h_val, counter, new_g, nxt))

    elapsed = time.perf_counter() - t0
    if not found:
        return make_search_result(False, [], explored, elapsed)
    return make_search_result(True, reconstruct_path(parent, end_t), explored, elapsed)
