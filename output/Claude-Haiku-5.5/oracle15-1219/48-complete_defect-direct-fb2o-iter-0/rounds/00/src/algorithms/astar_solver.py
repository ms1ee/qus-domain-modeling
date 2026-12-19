"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from .common import iter_neighbors, make_result, prepare_search, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two grid coordinates (admissible and consistent)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search.

    Priority is ``f = g + h`` where ``g`` is the true step cost from the start
    and ``h`` is the Manhattan distance to the end. With unit step costs and a
    consistent heuristic, the first time the end is expanded the path is optimal.

    Args:
        maze_matrix: 2D maze (0 = passable, nonzero = wall).
        start_point: ``[row, column]`` start coordinate.
        end_point: ``[row, column]`` end coordinate.

    Returns:
        dict: algorithm, found_solution, path, explored_nodes_count,
        search_time, path_length, error.
    """
    started = time.perf_counter()
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result("astar", [], 0, time.perf_counter() - started, str(exc))

    shape = passable.shape
    counter = itertools.count()
    heap = [(manhattan(start, end), 0, next(counter), start)]
    best_g = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0
    reached = False

    while heap:
        _, g_cost, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            reached = True
            break
        for nb in iter_neighbors(node, shape):
            if not passable[nb] or nb in closed:
                continue
            new_g = g_cost + 1
            if new_g < best_g.get(nb, float("inf")):
                best_g[nb] = new_g
                parents[nb] = node
                heapq.heappush(heap, (new_g + manhattan(nb, end), new_g, next(counter), nb))

    path = reconstruct_path(parents, end) if reached else []
    return make_result("astar", path, explored, time.perf_counter() - started)
