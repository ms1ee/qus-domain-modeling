"""Prim's algorithm based maze generation."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from algorithms.common import (
    Coord,
    build_generation_result,
    carve,
    cell_neighbors,
    last_cell_index,
    parse_maze_size,
    resolve_start,
    start_timer,
)
from config import WALL_VALUE


class PrimGenerator:
    """Generate perfect mazes with randomised Prim's algorithm.

    ``visited`` holds the visit flags of the cell lattice and ``memory`` is the
    list of frontier walls (edges from a visited cell to a neighbour). A random
    frontier wall is opened whenever it leads to an unvisited cell, which keeps
    the maze fully connected.
    """

    name = "prim"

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

        memory: List[Tuple[Coord, Coord]] = [
            (start, n) for n in cell_neighbors(start, rows, cols)
        ]
        while memory:
            index = rng.randrange(len(memory))
            memory[index], memory[-1] = memory[-1], memory[index]
            origin, target = memory.pop()
            if visited[target[0], target[1]]:
                continue
            carve(matrix, origin, target)
            visited[target[0], target[1]] = True
            for neighbour in cell_neighbors(target, rows, cols):
                if not visited[neighbour[0], neighbour[1]]:
                    memory.append((target, neighbour))

        end = (last_cell_index(rows), last_cell_index(cols))
        return build_generation_result(matrix, start, end, start_timer() - began)
