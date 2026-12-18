"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import open_neighbors, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search.

    The Manhattan heuristic is consistent for unit-cost 4-connected grids,
    so the first time the goal is expanded the path is optimal.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and algorithm.
    """
    _, grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, g, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(grid, node):
            if nb in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parents[nb] = node
                heapq.heappush(
                    heap,
                    (tentative + manhattan_distance(nb, end), tentative, next(counter), nb),
                )

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parents, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
        "algorithm": "astar",
    }
