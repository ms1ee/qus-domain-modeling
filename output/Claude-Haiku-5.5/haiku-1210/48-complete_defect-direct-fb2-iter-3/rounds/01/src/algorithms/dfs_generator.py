"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import Any, Dict, Optional, Sequence

import numpy as np

from algorithms.common import (
    build_generation_result,
    carve,
    cell_neighbors,
    last_cell_index,
    parse_maze_size,
    resolve_start,
    start_timer,
)
from config import WALL_VALUE


class DFSGenerator:
    """Generate perfect mazes with an iterative depth-first search.

    ``maze_map`` holds the maze (0 open, 1 wall) and ``maze_state`` tracks the
    visit status of each cell. ``memory`` is the stack of DFS states; a random
    unvisited neighbour is chosen for expansion, and the search backtracks by
    popping memory when no neighbour is left.
    """

    name = "dfs"

    def generate(self, size: Any, start_point: Optional[Sequence[int]] = (0, 0),
                 rng: Optional[random.Random] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            size: Maze dimensions as an int or [rows, columns].
            start_point: Starting cell as [row, column]; defaults to [0, 0].
            rng: Optional random generator for reproducible mazes.

        Returns:
            Dictionary with ``maze_matrix`` (uint8 ndarray), ``start_point``,
            ``end_point`` and ``generation_time``.

        Raises:
            TypeError, ValueError: On invalid size or start point.
        """
        began = start_timer()
        rows, cols = parse_maze_size(size)
        start = resolve_start(rows, cols, start_point)
        if rng is None:
            rng = random.Random()

        matrix = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        visited = np.zeros((rows, cols), dtype=bool)
        visited[start[0], start[1]] = True
        matrix[start[0], start[1]] = 0

        memory = [start]
        while memory:
            current = memory[-1]
            unvisited = [n for n in cell_neighbors(current, rows, cols)
                         if not visited[n[0], n[1]]]
            if not unvisited:
                memory.pop()
                continue
            nxt = rng.choice(unvisited)
            carve(matrix, current, nxt)
            visited[nxt[0], nxt[1]] = True
            memory.append(nxt)

        end = (last_cell_index(rows), last_cell_index(cols))
        return build_generation_result(matrix, start, end, start_timer() - began)
