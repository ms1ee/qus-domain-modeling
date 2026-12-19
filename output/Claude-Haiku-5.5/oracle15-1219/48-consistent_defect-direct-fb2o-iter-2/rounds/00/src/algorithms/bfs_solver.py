"""Breadth-first search pathfinding (guaranteed shortest path)."""

from collections import deque
from time import perf_counter

from algorithms.grid_utils import (
    build_search_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path using a FIFO queue.

    Returns a dict with found_solution, path (start to end), visited_order,
    explored_nodes_count, path_length, search_time, max_frontier_size, error.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = perf_counter()

    parent = {start: None}
    queue = deque([start])
    visited_order = []
    max_frontier = 1
    found = False

    while queue:
        node = queue.popleft()
        visited_order.append(node)
        if node == end:
            found = True
            break
        for neighbour in passable_neighbors(maze, node):
            if neighbour not in parent:
                parent[neighbour] = node
                queue.append(neighbour)
        if len(queue) > max_frontier:
            max_frontier = len(queue)

    elapsed = perf_counter() - t0
    nodes = reconstruct_path(parent, end) if found else []
    return build_search_result(found, nodes, visited_order, elapsed, max_frontier)
