"""Breadth-first search pathfinder (queue based, shortest path)."""

from collections import deque
from time import perf_counter

from algorithms.search_utils import (
    make_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path (in number of moves) using breadth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, algorithm and error.
    """
    t0 = perf_counter()
    info, err = prepare_search_inputs(maze_matrix, start_point, end_point)
    if err:
        return make_result("bfs", False, [], 0, perf_counter() - t0, err)

    grid = info["grid"]
    start = info["start"]
    end = info["end"]

    queue = deque([start])
    parent = {start: None}
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(grid, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)

    elapsed = perf_counter() - t0
    if not found:
        return make_result("bfs", False, [], explored, elapsed, "no path found")
    path = reconstruct_path(parent, start, end)
    return make_result("bfs", True, path, explored, elapsed)
