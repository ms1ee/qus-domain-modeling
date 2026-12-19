"""A* pathfinding with Manhattan distance heuristic."""

import heapq
import time

from algorithms.common import build_open_grid, build_result, iter_open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance heuristic between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal shortest path using A* search.

    The Manhattan heuristic is admissible and consistent on 4-connected unit-cost
    grids, so the returned path has the same length as BFS.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    began = time.perf_counter()
    open_grid = build_open_grid(maze_matrix)
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))

    g_cost = {start: 0}
    parents = {}
    closed = set()
    counter = 0
    h_start = manhattan(start, end)
    # heap entries: (f, h, counter, node); lower h breaks ties toward the goal
    heap = [(h_start, h_start, counter, start)]
    explored = 0
    found = False

    while heap:
        _, h_val, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        next_g = g_cost[node] + 1
        for nb in iter_open_neighbors(open_grid, node):
            if nb in closed:
                continue
            if nb not in g_cost or next_g < g_cost[nb]:
                g_cost[nb] = next_g
                parents[nb] = node
                h_nb = manhattan(nb, end)
                counter += 1
                heapq.heappush(heap, (next_g + h_nb, h_nb, counter, nb))

    path = reconstruct_path(parents, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - began)
