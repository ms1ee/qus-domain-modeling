"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from config import PATH, WALL

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search.

    The maze has ``size`` x ``size`` cells; the returned matrix has shape
    ``(2*size+1, 2*size+1)`` where cells sit at odd indices and walls
    between them occupy even indices.

    Attributes:
        size: Number of cells per side.
        maze_map: Maze matrix (uint8, 0 = path, 1 = wall).
        maze_state: Cell visit status matrix (0 = unvisited, 1 = visited).
        memory: DFS stack of cells currently on the search path.
    """

    def __init__(self, size: int, seed: Optional[int] = None) -> None:
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise ValueError("maze size must be an integer")
        if size < 1:
            raise ValueError("maze size must be a positive integer")
        self.size = int(size)
        self.rng = random.Random(seed)
        dim = 2 * self.size + 1
        self.maze_map = np.full((dim, dim), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((self.size, self.size), dtype=np.uint8)
        self.memory: List[Tuple[int, int]] = []

    def generate(self, start_point=(0, 0)) -> np.ndarray:
        """Generate a maze starting the carving at a cell.

        Args:
            start_point: Starting cell as [row, column] in cell coordinates.

        Returns:
            Maze matrix as a uint8 numpy array.

        Raises:
            ValueError: If the start cell is out of bounds.
        """
        r0, c0 = self._check_cell(start_point)
        self.maze_map.fill(WALL)
        self.maze_state.fill(0)
        self.memory.clear()

        self.maze_state[r0, c0] = 1
        self.maze_map[2 * r0 + 1, 2 * c0 + 1] = PATH
        self.memory.append((r0, c0))

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in _DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.size and 0 <= nc < self.size and self.maze_state[nr, nc] == 0:
                    options.append((nr, nc))
            if not options:
                self.memory.pop()
                continue
            nr, nc = self.rng.choice(options)
            # Carve the wall between the current cell and the chosen neighbour.
            self.maze_map[r + nr + 1, c + nc + 1] = PATH
            self.maze_map[2 * nr + 1, 2 * nc + 1] = PATH
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map.copy()

    def _check_cell(self, point) -> Tuple[int, int]:
        """Validate and return a cell coordinate."""
        if isinstance(point, np.ndarray):
            point = point.tolist()
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("start_point must be a [row, column] pair")
        r, c = point
        for value in (r, c):
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError("start_point coordinates must be integers")
        r, c = int(r), int(c)
        if not (0 <= r < self.size and 0 <= c < self.size):
            raise ValueError(
                f"start_point {[r, c]} is out of bounds for a maze with {self.size} cells per side"
            )
        return r, c
