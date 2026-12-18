"""Depth-first pathfinding with explicit stack and backtracking.

The current path is kept on a stack together with one neighbour iterator per
node, so the search backtracks without recursion. The first path found is
returned; it is valid but not necessarily the shortest.
"""

import time

from algorithms._common import iter_open_neighbors, make_result, prepare_search


def solve(maze_matrix, start_point, end_point):
    """Find a path with DFS.

    Returns a dict with found_solution, path (list of [row, col]),
    explored_nodes_count, path_length (number of coordinates on the path),
    search_time (seconds) and error (None or a message).
    """
    began = time.perf_counter()
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_result(False, [], 0, time.perf_counter() - began, str(exc))

    grid = passable.tolist()
    visited = {start}
    path = [start]
    explored = 1

    if start == end:
        return make_result(True, path, explored, time.perf_counter() - began)

    iterators = [iter(iter_open_neighbors(grid, start[0], start[1]))]
    found = False
    while iterators:
        try:
            nxt = next(iterators[-1])
        except StopIteration:
            iterators.pop()
            path.pop()
            continue
        if nxt in visited:
            continue
        visited.add(nxt)
        explored += 1
        path.append(nxt)
        if nxt == end:
            found = True
            break
        iterators.append(iter(iter_open_neighbors(grid, nxt[0], nxt[1])))

    elapsed = time.perf_counter() - began
    if not found:
        return make_result(False, [], explored, elapsed, "no path exists between start_point and end_point")
    return make_result(True, path, explored, elapsed)
