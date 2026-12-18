"""Depth-first search pathfinder (stack based)."""

from time import perf_counter

from algorithms.search_utils import (
    make_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    The returned path is valid but not necessarily the shortest one.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, algorithm and error.
    """
    t0 = perf_counter()
    info, err = prepare_search_inputs(maze_matrix, start_point, end_point)
    if err:
        return make_result("dfs", False, [], 0, perf_counter() - t0, err)

    grid = info["grid"]
    start = info["start"]
    end = info["end"]

    stack = [start]
    parent = {start: None}
    visited = set()
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(grid, node):
            if nb not in visited and nb not in parent:
                parent[nb] = node
                stack.append(nb)

    elapsed = perf_counter() - t0
    if not found:
        return make_result("dfs", False, [], explored, elapsed, "no path found")
    path = reconstruct_path(parent, start, end)
    return make_result("dfs", True, path, explored, elapsed)
