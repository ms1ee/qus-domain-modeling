"""Breadth-first search pathfinding (guarantees shortest path)."""

import time
from collections import deque

from algorithms.common import (
    PathResult,
    check_maze_matrix,
    check_open,
    open_neighbors,
    parse_point,
    reconstruct_path,
)


class BFSSolver:
    """Expands the search layer by layer using a FIFO queue."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        check_maze_matrix(maze_matrix)
        shape = maze_matrix.shape
        start = parse_point(start_point, "start_point", shape)
        end = parse_point(end_point, "end_point", shape)
        check_open(maze_matrix, start, "start_point")
        check_open(maze_matrix, end, "end_point")

        began = time.perf_counter()
        parents = {start: None}
        queue = deque([start])
        visited_order = []
        found = False
        while queue:
            node = queue.popleft()
            visited_order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(maze_matrix, node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    queue.append(neighbour)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=len(visited_order),
            search_time=elapsed,
            path_length=len(path),
            found=found,
            visited_order=visited_order,
        )
