"""Prim's algorithm based maze generation."""

import random
from time import perf_counter
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    cell_neighbors,
    cell_to_matrix,
    validate_generation_args,
    wall_between,
)


class PrimGenerator:
    """Generates a perfect maze with randomized Prim's algorithm.

    ``visit_flags`` holds the visit status of each logical cell and
    ``wall_status`` holds the matrix (0 = passage, 1 = wall). ``memory`` is the
    list of candidate walls (origin cell, target cell) on the frontier.
    """

    def __init__(self, size: int, start_point: Any = None,
                 rng: Optional[random.Random] = None) -> None:
        self.size, start = validate_generation_args(size, start_point)
        self.start_point = [start[0], start[1]]
        self._rng = rng if rng is not None else random.Random()
        dim = 2 * self.size + 1
        self.visit_flags = np.zeros((self.size, self.size), dtype=bool)
        self.wall_status = np.ones((dim, dim), dtype=np.uint8)
        self.memory: list = []

    def _visit(self, cell: tuple) -> None:
        """Mark a cell visited, open it, and add its frontier walls to memory."""
        self.visit_flags[cell] = True
        self.wall_status[cell_to_matrix(cell)] = 0
        for neighbour in cell_neighbors(cell, self.size):
            if not self.visit_flags[neighbour]:
                self.memory.append((cell, neighbour))

    def generate(self) -> Dict[str, Any]:
        """Generate the maze.

        Returns a dict with maze_matrix (uint8), generation_time (float),
        start_point and end_point (matrix coordinates [row, column]).
        """
        begin = perf_counter()
        size = self.size
        dim = 2 * size + 1
        self.visit_flags = np.zeros((size, size), dtype=bool)
        self.wall_status = np.ones((dim, dim), dtype=np.uint8)
        self.memory = []

        start = (self.start_point[0], self.start_point[1])
        self._visit(start)
        while self.memory:
            idx = self._rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            origin, target = self.memory.pop()
            if self.visit_flags[target]:
                continue
            self.wall_status[wall_between(origin, target)] = 0
            self._visit(target)

        elapsed = perf_counter() - begin
        start_matrix = cell_to_matrix(start)
        end_matrix = cell_to_matrix((size - 1, size - 1))
        return {
            "maze_matrix": self.wall_status.copy(),
            "generation_time": float(elapsed),
            "start_point": [start_matrix[0], start_matrix[1]],
            "end_point": [end_matrix[0], end_matrix[1]],
        }
