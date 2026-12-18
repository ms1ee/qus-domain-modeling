"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import make_result, neighbors, prepare_search, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two (row, col) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    The Manhattan heuristic is admissible and consistent on a unit-cost grid,
    so the returned path has the same length as the BFS path.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_result(False, [], 0, 0.0, str(exc))

    cells = grid.tolist()
    counter = itertools.count()
    g_cost = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0

    h_start = manhattan(start, end)
    heap = [(h_start, h_start, next(counter), start)]

    t0 = time.perf_counter()
    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            break
        g_node = g_cost[node]
        for nb in neighbors(cells, node[0], node[1]):
            if nb in closed:
                continue
            new_g = g_node + 1
            if new_g < g_cost.get(nb, float("inf")):
                g_cost[nb] = new_g
                parents[nb] = node
                h_nb = manhattan(nb, end)
                heapq.heappush(heap, (new_g + h_nb, h_nb, next(counter), nb))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, start, end)
    return make_result(bool(path), path, explored, elapsed)
