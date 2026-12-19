"""Depth-first (recursive backtracker) maze generation."""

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


class DFSGenerator:
    """Generates a perfect maze with an iterative depth-first search.

    ``size`` is the number of logical cells per side; the resulting matrix
    has shape (2*size+1, 2*size+1) with 0 = passage and 1 = wall.
    ``start_point`` is given in cell coordinates [row, column].
    """

    def __init__(self, size: int, start_point: Any = None,
                 rng: Optional[random.Random] = None) -> None:
        self.size, start = validate_generation_args(size, start_point)
        self.start_point = [start[0], start[1]]
        self._rng = rng if rng is not None else random.Random()
        dim = 2 * self.size + 1
        self.maze_map = np.ones((dim, dim), dtype=np.uint8)
        self.maze_state = np.zeros((self.size, self.size), dtype=bool)
        self.memory: list = []

    def generate(self) -> Dict[str, Any]:
        """Generate the maze.

        Returns a dict with maze_matrix (uint8), generation_time (float),
        start_point and end_point (matrix coordinates [row, column]).
        """
        begin = perf_counter()
        size = self.size
        dim = 2 * size + 1
        self.maze_map = np.ones((dim, dim), dtype=np.uint8)
        self.maze_state = np.zeros((size, size), dtype=bool)
        self.memory = []

        start = (self.start_point[0], self.start_point[1])
        self.maze_state[start] = True
        self.maze_map[cell_to_matrix(start)] = 0
        self.memory.append(start)

        while self.memory:
            current = self.memory[-1]
            candidates = [
                nb for nb in cell_neighbors(current, size) if not self.maze_state[nb]
            ]
            if not candidates:
                self.memory.pop()
                continue
            nxt = self._rng.choice(candidates)
            self.maze_map[wall_between(current, nxt)] = 0
            self.maze_map[cell_to_matrix(nxt)] = 0
            self.maze_state[nxt] = True
            self.memory.append(nxt)

        elapsed = perf_counter() - begin
        start_matrix = cell_to_matrix(start)
        end_matrix = cell_to_matrix((size - 1, size - 1))
        return {
            "maze_matrix": self.maze_map.copy(),
            "generation_time": float(elapsed),
            "start_point": [start_matrix[0], start_matrix[1]],
            "end_point": [end_matrix[0], end_matrix[1]],
        }
