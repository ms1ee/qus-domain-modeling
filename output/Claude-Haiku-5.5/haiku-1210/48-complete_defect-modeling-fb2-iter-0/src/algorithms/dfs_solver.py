"""Depth-first search pathfinding."""

from __future__ import annotations

import time
from typing import Dict, List, Optional

import numpy as np

from algorithms.common import (
    OPEN,
    Coord,
    PathResult,
    iter_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path using an explicit stack (depth-first, with backtracking).

    The stack gives the backtracking behaviour: when a branch is exhausted the
    search pops back to the most recent unexplored node. Parent pointers record
    the search tree, from which the path is reconstructed. The resulting path is
    valid but not necessarily the shortest.

    Attributes:
        stack: current DFS stack.
        visited_matrix: boolean matrix of discovered cells.
    """

    def __init__(self) -> None:
        self.stack: List[Coord] = []
        self.visited_matrix: Optional[np.ndarray] = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        """Search for a path. Raises ValueError for invalid inputs."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        shape = maze.shape

        started = time.perf_counter()
        visited = np.zeros(shape, dtype=bool)
        parents: Dict[Coord, Coord] = {}
        self.stack = [start]
        visited[start] = True
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(shape, node):
                if maze[neighbor] == OPEN and not visited[neighbor]:
                    visited[neighbor] = True
                    parents[neighbor] = node
                    self.stack.append(neighbor)

        elapsed = time.perf_counter() - started
        self.visited_matrix = visited
        if not found:
            return PathResult([], explored, elapsed, 0, False)
        path = reconstruct_path(parents, start, end)
        return PathResult(path, explored, elapsed, len(path), True)
