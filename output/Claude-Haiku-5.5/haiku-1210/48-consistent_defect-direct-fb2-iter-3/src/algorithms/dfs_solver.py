"""Depth-first search pathfinding."""

import time

from utils.grid_utils import (
    build_result,
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with an explicit-stack depth-first search.

    Returns a dict with found_solution, path (start -> end list of [row, col]),
    explored_nodes_count, path_length (number of cells in path), search_time
    and visit_order (all visited nodes in visiting order).

    Raises:
        ValueError: on invalid maze, points or endpoints that are walls.
    """
    maze, start, end, mask = prepare_search(maze_matrix, start_point, end_point)
    rows, cols = maze.shape

    began = time.perf_counter()
    visited = [[False] * cols for _ in range(rows)]
    parent = {start: None}
    stack = [start]
    visit_order = []
    found = False

    while stack:
        node = stack.pop()
        r, c = node
        if visited[r][c]:
            continue
        visited[r][c] = True
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in iter_open_neighbors(mask, node):
            if not visited[nb[0]][nb[1]]:
                parent[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, len(visit_order), elapsed, visit_order)
