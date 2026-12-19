"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""

from __future__ import annotations

import time
from collections import deque

from algorithms.common import (
    SearchResult,
    check_endpoints,
    ensure_maze,
    iter_neighbors,
    parse_point,
    reconstruct_path,
    to_coord_list,
)


class BFSSolver:
    """Queue-based breadth-first search that returns a shortest path."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze = ensure_maze(maze_matrix)
        start = parse_point(start_point, maze.shape, "start_point")
        end = parse_point(end_point, maze.shape, "end_point")
        check_endpoints(maze, start, end)

        began = time.perf_counter()
        parent = {start: None}
        queue = deque([start])
        visit_order = [start]
        explored = 0
        found = False

        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nxt in iter_neighbors(maze, node):
                if nxt not in parent:
                    parent[nxt] = node
                    queue.append(nxt)
                    visit_order.append(nxt)

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult(
                path=[],
                nodes_explored=explored,
                search_time=elapsed,
                path_length=0,
                found=False,
                visited_order=to_coord_list(visit_order),
            )
        path = reconstruct_path(parent, end)
        return SearchResult(
            path=to_coord_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=True,
            visited_order=to_coord_list(visit_order),
        )
