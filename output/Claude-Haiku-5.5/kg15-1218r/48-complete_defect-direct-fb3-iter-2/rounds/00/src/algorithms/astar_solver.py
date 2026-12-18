"""A* path finding with a Manhattan distance heuristic."""

import heapq
import time

from algorithms.common import (
    make_search_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan_distance(node, goal):
    """Admissible and consistent heuristic for 4-connected grids."""
    return abs(node[0] - goal[0]) + abs(node[1] - goal[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path from start_point to end_point using A*.

    Returns:
        dict with found_solution, path (list of [row, col]), explored_nodes_count,
        path_length (number of cells on the path), search_time and error.
    """
    t0 = time.perf_counter()
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_search_result(False, [], 0, t0, error=str(exc))

    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    h_start = manhattan_distance(start, end)
    counter = 0
    # Heap entries: (f = g + h, h, insertion counter, node)
    heap = [(h_start, h_start, counter, start)]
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
        g_node = g_score[node]
        for neighbour in passable_neighbors(grid, node):
            tentative = g_node + 1
            if neighbour not in g_score or tentative < g_score[neighbour]:
                g_score[neighbour] = tentative
                parents[neighbour] = node
                h_value = manhattan_distance(neighbour, end)
                counter += 1
                heapq.heappush(heap, (tentative + h_value, h_value, counter, neighbour))

    path = reconstruct_path(parents, end) if found else []
    return make_search_result(found, path, explored, t0)
