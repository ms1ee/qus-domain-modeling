"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import build_result, iter_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two (row, col) coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    The Manhattan distance is admissible and consistent on a 4-connected grid,
    so the first path found to the end is a shortest path.

    Args:
        maze_matrix: 2D array, 0 = path, 1 = wall (already validated).
        start_point: (row, col) start coordinates.
        end_point: (row, col) end coordinates.

    Returns:
        dict: found_solution, path (from end to start), explored_nodes_count,
        path_length (number of cells in path), search_time, visited_order.
    """
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))
    shape = maze_matrix.shape

    t0 = time.perf_counter()
    counter = itertools.count()
    h_start = manhattan(start, end)
    # heap entries: (f = g + h, h, tie-break counter, node)
    heap = [(h_start, h_start, next(counter), start)]
    g_cost = {start: 0}
    parent = {start: None}
    closed = set()
    visited_order = []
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
        for nb in iter_neighbors(node, shape):
            if nb in closed or maze_matrix[nb[0], nb[1]] != 0:
                continue
            new_g = g_cost[node] + 1
            if nb not in g_cost or new_g < g_cost[nb]:
                g_cost[nb] = new_g
                parent[nb] = node
                h_val = manhattan(nb, end)
                heapq.heappush(heap, (new_g + h_val, h_val, next(counter), nb))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, visited_order, len(closed), elapsed)
