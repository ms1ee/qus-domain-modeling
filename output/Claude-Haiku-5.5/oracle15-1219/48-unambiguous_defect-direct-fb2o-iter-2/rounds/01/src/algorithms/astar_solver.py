"""A* pathfinding with Manhattan distance heuristic."""

import heapq
import time

from algorithms.common import (
    MazeError,
    open_neighbors,
    prepare_inputs,
    reconstruct_path,
    solver_result,
)


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search (consistent heuristic).

    Returns:
        dict with success, algorithm, found_solution, path, explored_nodes_count,
        path_length, search_time, error.
    """
    try:
        maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    except MazeError as exc:
        return solver_result("astar", error=str(exc))

    t0 = time.perf_counter()
    counter = 0
    heap = [(manhattan_distance(start, end), 0, counter, start)]
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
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
        for nb in open_neighbors(maze, node[0], node[1]):
            if nb in closed:
                continue
            tentative = g_cur + 1
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parent[nb] = node
                counter += 1
                f_val = tentative + manhattan_distance(nb, end)
                heapq.heappush(heap, (f_val, tentative, counter, nb))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return solver_result("astar", found, path, explored, elapsed)
