"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import time

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* search.

    The Manhattan distance is admissible and consistent on a 4-connected
    unit-cost grid, so the returned path is optimal (same length as BFS).

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and error.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result(error=str(exc))

    def heuristic(node):
        return abs(node[0] - end[0]) + abs(node[1] - end[1])

    began = time.perf_counter()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h_start = heuristic(start)
    # Heap entries: (f = g + h, h, tie-breaker counter, node)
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
        for neighbour in open_neighbors(grid, node):
            if neighbour in closed:
                continue
            tentative = g_score[node] + 1
            if tentative < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = tentative
                parent[neighbour] = node
                h_value = heuristic(neighbour)
                heapq.heappush(heap, (tentative + h_value, h_value, counter, neighbour))
                counter += 1

    elapsed = time.perf_counter() - began
    if not found:
        return make_result(False, [], explored, elapsed)
    return make_result(True, reconstruct_path(parent, end), explored, elapsed)
