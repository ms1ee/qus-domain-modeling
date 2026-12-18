"""A* pathfinding with an admissible Manhattan-distance heuristic."""

import heapq
import time

from algorithms.common import iter_neighbors, make_result, prepare_search, reconstruct_path


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    Returns:
        dict with found_solution, path (start->end), explored_nodes_count,
        path_length, search_time and error.
    """
    grid, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error:
        return make_result(False, [], 0, 0, 0.0, error)

    def heuristic(node):
        return abs(node[0] - end[0]) + abs(node[1] - end[1])

    t0 = time.perf_counter()
    g_cost = {start: 0}
    parent = {start: None}
    closed = set()
    h_start = heuristic(start)
    # Heap entries: (f, h, counter, node). Ties on f prefer smaller h.
    heap = [(h_start, h_start, 0, start)]
    counter = 1
    explored = 0
    found = False
    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in iter_neighbors(grid, node):
            tentative = g_cost[node] + 1
            if nb not in g_cost or tentative < g_cost[nb]:
                g_cost[nb] = tentative
                parent[nb] = node
                h_val = heuristic(nb)
                heapq.heappush(heap, (tentative + h_val, h_val, counter, nb))
                counter += 1
    elapsed = time.perf_counter() - t0

    if not found:
        return make_result(False, [], explored, 0, elapsed, "no path found from start to end")
    path = reconstruct_path(parent, start, end)
    return make_result(True, path, explored, len(path), elapsed)
