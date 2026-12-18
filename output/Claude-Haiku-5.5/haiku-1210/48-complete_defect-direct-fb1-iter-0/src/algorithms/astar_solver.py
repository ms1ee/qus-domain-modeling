"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import time

from maze_utils import make_solver_result, passable_neighbors, prepare_search, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two (row, col) tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path with A* (unit step costs, consistent heuristic).

    Heap entries are ordered by f = g + h, then by larger g (closer to the goal
    on ties), then by insertion order, which keeps the expansion count low while
    still returning an optimal path.

    Returns:
        dict: algorithm, found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_solver_result("astar", False, [], 0, 0.0, error=str(exc))

    began = time.perf_counter()
    g_cost = {start: 0}
    parents = {start: None}
    closed = set()
    heap = [(manhattan(start, end), 0, 0, start)]
    counter = 0
    explored = 0
    found = False
    while heap:
        _, neg_g, _, node = heapq.heappop(heap)
        g = -neg_g
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in passable_neighbors(maze, node):
            if nb in closed:
                continue
            new_g = g + 1
            if nb not in g_cost or new_g < g_cost[nb]:
                g_cost[nb] = new_g
                parents[nb] = node
                counter += 1
                heapq.heappush(
                    heap,
                    (new_g + manhattan(nb, end), -new_g, counter, nb),
                )
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, end) if found else []
    return make_solver_result("astar", found, path, explored, elapsed)
