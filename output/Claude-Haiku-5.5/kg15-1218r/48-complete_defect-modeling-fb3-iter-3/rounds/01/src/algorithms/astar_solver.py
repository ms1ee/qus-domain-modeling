"""A* pathfinding with Manhattan distance heuristic."""
import heapq
import itertools
import time

from algorithms.common import build_result, open_neighbors, prepare_search, reconstruct_path


def manhattan_distance(a, b):
    """Return the Manhattan distance between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    Returns:
        Dict with found_solution, path, explored_nodes_count,
        path_length and search_time.

    Raises:
        ValueError: On invalid maze or endpoints.
    """
    arr, start, end = prepare_search(maze_matrix, start_point, end_point)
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
        for nb in open_neighbors(arr, node):
            if nb in closed:
                continue
            new_g = g + 1
            if new_g < g_score.get(nb, float("inf")):
                g_score[nb] = new_g
                parents[nb] = node
                f = new_g + manhattan_distance(nb, end)
                heapq.heappush(heap, (f, new_g, next(counter), nb))
    elapsed = time.perf_counter() - t0
    path_nodes = reconstruct_path(parents, end) if found else []
    return build_result(path_nodes, explored, elapsed)
