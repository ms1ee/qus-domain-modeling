"""Prim's algorithm based maze generation."""

from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from config import PATH, WALL

_N, _S, _W, _E = 0, 1, 2, 3
_DELTAS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_OPPOSITE = (_S, _N, _E, _W)


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm.

    Each cell is described by a vector of depth 5:
    index 0 is the visit flag, indices 1..4 are wall flags for
    north, south, west and east (1 = wall present, 0 = passage open).

    Attributes:
        size: Number of cells per side.
        cell_vector: Array of shape (size, size, 5) (uint8).
        visit_flags: View of the visit flags, shape (size, size).
        wall_status: View of the wall flags, shape (size, size, 4).
        memory: Frontier list of (row, col, direction) candidate edges.
    """

    VECTOR_DEPTH = 5

    def __init__(self, size: int, seed: Optional[int] = None) -> None:
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise ValueError("maze size must be an integer")
        if size < 1:
            raise ValueError("maze size must be a positive integer")
        self.size = int(size)
        self.rng = random.Random(seed)
        self.cell_vector = np.zeros((self.size, self.size, self.VECTOR_DEPTH), dtype=np.uint8)
        self.cell_vector[:, :, 1:] = 1
        self.visit_flags = self.cell_vector[:, :, 0]
        self.wall_status = self.cell_vector[:, :, 1:]
        self.memory: List[Tuple[int, int, int]] = []

    def generate(self, start_point=(0, 0)) -> np.ndarray:
        """Generate a maze growing outward from a start cell.

        Args:
            start_point: Starting cell as [row, column] in cell coordinates.

        Returns:
            Maze matrix as a uint8 numpy array (0 = path, 1 = wall).

        Raises:
            ValueError: If the start cell is out of bounds.
        """
        r0, c0 = self._check_cell(start_point)
        self.cell_vector[:, :, :] = 0
        self.cell_vector[:, :, 1:] = 1
        self.memory.clear()

        self.visit_flags[r0, c0] = 1
        self._add_frontier(r0, c0)
        while self.memory:
            idx = self.rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, d = self.memory.pop()
            dr, dc = _DELTAS[d]
            nr, nc = r + dr, c + dc
            if self.visit_flags[nr, nc]:
                continue
            self.wall_status[r, c, d] = 0
            self.wall_status[nr, nc, _OPPOSITE[d]] = 0
            self.visit_flags[nr, nc] = 1
            self._add_frontier(nr, nc)

        return self.to_maze_matrix()

    def to_maze_matrix(self) -> np.ndarray:
        """Convert the cell wall status into a (2n+1) x (2n+1) maze matrix."""
        n = self.size
        matrix = np.full((2 * n + 1, 2 * n + 1), WALL, dtype=np.uint8)
        for r in range(n):
            for c in range(n):
                matrix[2 * r + 1, 2 * c + 1] = PATH
                if self.wall_status[r, c, _S] == 0:
                    matrix[2 * r + 2, 2 * c + 1] = PATH
                if self.wall_status[r, c, _E] == 0:
                    matrix[2 * r + 1, 2 * c + 2] = PATH
        return matrix

    def _add_frontier(self, r: int, c: int) -> None:
        """Push candidate edges leaving cell (r, c) onto the frontier."""
        for d, (dr, dc) in enumerate(_DELTAS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                self.memory.append((r, c, d))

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
