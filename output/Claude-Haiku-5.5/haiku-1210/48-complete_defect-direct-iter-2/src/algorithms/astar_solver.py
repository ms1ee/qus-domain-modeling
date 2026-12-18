"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import iter_open_neighbors, make_result, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path from start to end using A* search.

    Priority is f = g + h where g is the number of steps from the start and
    h is the Manhattan distance to the end. The heuristic is consistent on a
    unit-cost grid, so the first path found to the end is optimal.

    Returns:
        dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time and error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result(False, [], 0, 0.0, error=str(exc))

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, g, _, current = heapq.heappop(heap)
        if current in closed:
            continue
        closed.add(current)
        explored += 1
        if current == end:
            found = True
            break
        for nb in iter_open_neighbors(maze, current):
            if nb in closed:
                continue
            new_g = g + 1
            if new_g < g_score.get(nb, float("inf")):
                g_score[nb] = new_g
                parent[nb] = current
                f = new_g + manhattan_distance(nb, end)
                heapq.heappush(heap, (f, new_g, next(counter), nb))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
