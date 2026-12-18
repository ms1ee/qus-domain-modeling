"""Depth-first search (recursive backtracker) maze generator."""

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from config import DEFAULT_START_POINT, PATH, WALL
from utils.grid import (build_generation_result, cell_bounds, connect_point,
                        farthest_cell, normalize_point, parse_size, snap_start_cell)


class DFSGenerator:
    """Generates an acyclic, connected maze using iterative DFS with a memory stack."""

    name = "dfs"

    def generate(self, size: Any, start_point: Any = None,
                 rng: Optional[random.Random] = None) -> Dict[str, Any]:
        rows, cols = parse_size(size)
        start = normalize_point(start_point if start_point is not None else DEFAULT_START_POINT,
                                (rows, cols), "start_point")
        rng = rng if rng is not None else random.Random()
        max_r, max_c = cell_bounds(rows, cols)

        t0 = time.perf_counter()
        maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        maze_state = np.zeros((rows, cols), dtype=np.uint8)  # 0 = unvisited, 1 = visited

        cell = snap_start_cell(start, rows, cols)
        memory = [cell]
        maze_map[cell[0], cell[1]] = PATH
        maze_state[cell[0], cell[1]] = 1
        max_depth = 1

        while memory:
            r, c = memory[-1]
            unvisited = []
            for dr, dc in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                nr, nc = r + dr, c + dc
                if 1 <= nr <= max_r and 1 <= nc <= max_c and maze_state[nr, nc] == 0:
                    unvisited.append((nr, nc))
            if unvisited:
                nr, nc = rng.choice(unvisited)
                maze_map[(r + nr) // 2, (c + nc) // 2] = PATH
                maze_map[nr, nc] = PATH
                maze_state[nr, nc] = 1
                memory.append((nr, nc))
                max_depth = max(max_depth, len(memory))
            else:
                memory.pop()

        connect_point(maze_map, start)
        end = farthest_cell(maze_map, start)
        elapsed = time.perf_counter() - t0
        return build_generation_result(maze_map, start, end, elapsed,
                                       {"max_stack_depth": max_depth,
                                        "algorithm": self.name})
