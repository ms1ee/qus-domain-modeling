"""Depth-first-search (recursive backtracker) maze generation."""

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import farthest_open_cell, normalize_point, normalize_size
from config import DEFAULT_DFS_START, PATH_VALUE, WALL_VALUE


class DFSGenerator:
    """Generate an acyclic, connected maze with a randomized DFS carver.

    Nodes sit on even matrix coordinates; odd coordinates are passages or
    walls between neighbouring nodes. ``maze_map`` stores the maze (0 = path,
    1 = wall) and ``maze_state`` stores the visit status of every node.
    """

    def generate(self, size: Any, start_point: Any = None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with ``maze_matrix`` (uint8), ``start_point``,
        ``end_point`` (the farthest node from the start) and
        ``generation_time`` (seconds). Raises ValueError on invalid input.
        """
        rows, cols = normalize_size(size)
        start = normalize_point(DEFAULT_DFS_START if start_point is None else start_point, "start_point")
        s_row, s_col = start
        if not (0 <= s_row < rows and 0 <= s_col < cols):
            raise ValueError(
                f"start_point {start} is out of bounds for maze of size {rows}x{cols}"
            )

        # Snap the starting point onto the node grid (even coordinates).
        node_rows = (rows + 1) // 2
        node_cols = (cols + 1) // 2
        s_row = min((s_row // 2) * 2, 2 * (node_rows - 1))
        s_col = min((s_col // 2) * 2, 2 * (node_cols - 1))

        rng = random.Random(seed)
        t0 = time.perf_counter()

        maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        maze_state = np.zeros((rows, cols), dtype=np.uint8)

        maze_map[s_row, s_col] = PATH_VALUE
        maze_state[s_row, s_col] = 1
        memory = [(s_row, s_col)]  # DFS stack of visited nodes

        while memory:
            r, c = memory[-1]
            unvisited = []
            for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                n_row, n_col = r + d_row, c + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                    unvisited.append((n_row, n_col, d_row, d_col))
            if unvisited:
                n_row, n_col, d_row, d_col = rng.choice(unvisited)
                # Open the passage between the current node and the chosen node.
                maze_map[r + d_row // 2, c + d_col // 2] = PATH_VALUE
                maze_map[n_row, n_col] = PATH_VALUE
                maze_state[n_row, n_col] = 1
                memory.append((n_row, n_col))
            else:
                memory.pop()  # backtrack

        end = farthest_open_cell(maze_map, (s_row, s_col))
        elapsed = time.perf_counter() - t0

        return {
            "maze_matrix": maze_map,
            "maze_state": maze_state,
            "start_point": [s_row, s_col],
            "end_point": end,
            "generation_time": elapsed,
        }
