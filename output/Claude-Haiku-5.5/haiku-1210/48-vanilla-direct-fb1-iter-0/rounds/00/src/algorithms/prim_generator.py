"""Randomized Prim maze generator using a per-cell wall-status vector."""

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from config import DEFAULT_START_POINT, PATH, WALL
from utils.grid import (build_generation_result, cell_bounds, connect_point,
                        farthest_cell, normalize_point, parse_size, snap_start_cell)

# Vector layout per cell (depth 5): [visited, north, south, west, east]
# Wall status: 1 = wall present, 0 = opened.
VISITED = 0
NORTH, SOUTH, WEST, EAST = 1, 2, 3, 4
CELL_STEPS = {NORTH: (-2, 0), SOUTH: (2, 0), WEST: (0, -2), EAST: (0, 2)}
OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, WEST: EAST, EAST: WEST}
MID_STEP = {NORTH: (-1, 0), SOUTH: (1, 0), WEST: (0, -1), EAST: (0, 1)}


class PrimGenerator:
    """Generates an acyclic, connected maze with randomized Prim's algorithm."""

    name = "prim"

    def generate(self, size: Any, start_point: Any = None,
                 rng: Optional[random.Random] = None) -> Dict[str, Any]:
        rows, cols = parse_size(size)
        start = normalize_point(start_point if start_point is not None else DEFAULT_START_POINT,
                                (rows, cols), "start_point")
        rng = rng if rng is not None else random.Random()
        max_r, max_c = cell_bounds(rows, cols)

        t0 = time.perf_counter()
        cell_grid = np.zeros((rows, cols, 5), dtype=np.uint8)
        cell_grid[1:max_r + 1:2, 1:max_c + 1:2, 1:] = 1  # all cell walls present

        def in_cell_range(r: int, c: int) -> bool:
            return 1 <= r <= max_r and 1 <= c <= max_c

        def add_frontier(r: int, c: int) -> None:
            for k, (dr, dc) in CELL_STEPS.items():
                if in_cell_range(r + dr, c + dc):
                    frontier.append((r, c, k))

        cr, cc = snap_start_cell(start, rows, cols)
        cell_grid[cr, cc, VISITED] = 1
        frontier = []
        add_frontier(cr, cc)
        memory = []  # opened walls: (row, col, direction)

        while frontier:
            idx = rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            r, c, k = frontier.pop()
            dr, dc = CELL_STEPS[k]
            nr, nc = r + dr, c + dc
            if cell_grid[nr, nc, VISITED]:
                continue
            cell_grid[r, c, k] = 0
            cell_grid[nr, nc, OPPOSITE[k]] = 0
            cell_grid[nr, nc, VISITED] = 1
            memory.append((r, c, k))
            add_frontier(nr, nc)

        # Convert the wall-status vector grid into the standard maze matrix.
        maze = np.full((rows, cols), WALL, dtype=np.uint8)
        for r in range(1, max_r + 1, 2):
            for c in range(1, max_c + 1, 2):
                if cell_grid[r, c, VISITED]:
                    maze[r, c] = PATH
                    for k, (mr, mc) in MID_STEP.items():
                        if cell_grid[r, c, k] == 0:
                            maze[r + mr, c + mc] = PATH

        connect_point(maze, start)
        end = farthest_cell(maze, start)
        elapsed = time.perf_counter() - t0
        return build_generation_result(maze, start, end, elapsed,
                                       {"opened_walls": len(memory),
                                        "algorithm": self.name})
