"""Prim-style randomized maze generation based on frontier walls."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

import numpy as np

from algorithms.maze_grid import CellGrid, resolve_start

PRIM_OFFSET = 1
PRIM_DEFAULT_START = (1, 1)

WallEdge = Tuple[Tuple[int, int], Tuple[int, int]]


class PrimGenerator:
    """Generates a connected, acyclic maze with Prim's algorithm.

    ``memory`` records the walls that were opened, in order. ``frontier``
    holds the candidate walls adjacent to the already-visited region.
    """

    algorithm_name = "prim"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.memory: List[WallEdge] = []
        self.frontier: List[WallEdge] = []

    def generate(self, size: int, start_point=PRIM_DEFAULT_START) -> np.ndarray:
        """Return an int32 maze matrix (0 = path, 1 = wall) grown from start_point."""
        grid = CellGrid(size, PRIM_OFFSET)
        start = resolve_start(size, PRIM_OFFSET, start_point, PRIM_DEFAULT_START)
        si, sj = grid.index_of(start)
        grid.cells[si][sj].visited = True
        self.memory = []
        self.frontier = [((si, sj), nb) for nb in grid.neighbors(si, sj)]
        while self.frontier:
            idx = self.rng.randrange(len(self.frontier))
            self.frontier[idx], self.frontier[-1] = self.frontier[-1], self.frontier[idx]
            origin, target = self.frontier.pop()
            ti, tj = target
            if grid.cells[ti][tj].visited:
                continue
            grid.open_wall(origin, target)
            self.memory.append((origin, target))
            grid.cells[ti][tj].visited = True
            for nb in grid.neighbors(ti, tj):
                if not grid.cells[nb[0]][nb[1]].visited:
                    self.frontier.append(((ti, tj), nb))
        return grid.to_matrix(np.int32)
