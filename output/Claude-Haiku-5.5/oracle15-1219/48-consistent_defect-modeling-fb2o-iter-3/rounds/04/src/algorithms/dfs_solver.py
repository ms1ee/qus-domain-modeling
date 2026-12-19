"""Depth-first search pathfinding with backtracking trail."""

from __future__ import annotations

import time

import numpy as np

from algorithms.common import (
    SearchResult,
    check_endpoints,
    ensure_maze,
    iter_neighbors,
    parse_point,
    to_coord_list,
)


class DFSSolver:
    """Stack-based depth-first search.

    The returned path is the walk performed by the search from start to end,
    including backtracking steps, so every consecutive pair is adjacent.
    """

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze = ensure_maze(maze_matrix)
        start = parse_point(start_point, maze.shape, "start_point")
        end = parse_point(end_point, maze.shape, "end_point")
        check_endpoints(maze, start, end)

        began = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        visited[start] = True
        visit_order = [start]
        trail = [start]
        explored = 1
        found = start == end
        stack = [(start, iter_neighbors(maze, start))]

        while stack and not found:
            node, neighbor_iter = stack[-1]
            advanced = False
            for nxt in neighbor_iter:
                if visited[nxt]:
                    continue
                visited[nxt] = True
                explored += 1
                visit_order.append(nxt)
                trail.append(nxt)
                advanced = True
                if nxt == end:
                    found = True
                else:
                    stack.append((nxt, iter_neighbors(maze, nxt)))
                break
            if not advanced:
                stack.pop()
                if stack:
                    trail.append(stack[-1][0])

        elapsed = time.perf_counter() - began
        if found:
            return SearchResult(
                path=to_coord_list(trail),
                nodes_explored=explored,
                search_time=elapsed,
                path_length=len(trail),
                found=True,
                visited_order=to_coord_list(visit_order),
            )
        return SearchResult(
            path=[],
            nodes_explored=explored,
            search_time=elapsed,
            path_length=0,
            found=False,
            visited_order=to_coord_list(visit_order),
        )
