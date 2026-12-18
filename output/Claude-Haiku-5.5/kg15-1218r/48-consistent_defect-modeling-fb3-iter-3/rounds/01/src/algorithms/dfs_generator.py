"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import coerce_point, validate_size

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates perfect (acyclic, connected) mazes with depth-first search.

    Cells at even matrix coordinates are nodes; odd-indexed cells between
    nodes are carved passages or walls. Output matrix: 0 = path, 1 = wall.

    Attributes:
        memory: stack of node states used by the DFS (node-grid coordinates).
        maze_map: the maze matrix (uint8, shape == requested size).
        maze_state: node visit status matrix (0 unvisited, 1 visited).
    """

    name = "dfs"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self.memory: List[Tuple[int, int]] = []
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[np.ndarray] = None

    def generate(self, size, start_point=None) -> Dict[str, object]:
        """Generate a maze.

        Args:
            size: (rows, cols) or a single int for a square maze.
            start_point: [row, column] in matrix coordinates; snapped to the
                nearest node position (even row and column). Default [0, 0].

        Returns:
            dict with keys maze_matrix (uint8 ndarray), start_point and
            end_point (both [row, column]).
        """
        rows, cols = validate_size(size, minimum=1)
        node_rows = (rows + 1) // 2
        node_cols = (cols + 1) // 2

        if start_point is None:
            start_point = (0, 0)
        sr, sc = coerce_point(start_point, "start_point")
        if not (0 <= sr < rows and 0 <= sc < cols):
            raise ValueError(
                f"start_point [{sr}, {sc}] is out of bounds for maze of shape ({rows}, {cols})"
            )
        start_node = (min(sr // 2, node_rows - 1), min(sc // 2, node_cols - 1))

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((node_rows, node_cols), dtype=np.uint8)
        self.memory = [start_node]
        self.maze_state[start_node] = 1
        self.maze_map[2 * start_node[0], 2 * start_node[1]] = 0

        while self.memory:
            nr, nc = self.memory[-1]
            options: List[Tuple[int, int]] = []
            for dr, dc in DIRECTIONS:
                tr, tc = nr + dr, nc + dc
                if 0 <= tr < node_rows and 0 <= tc < node_cols and self.maze_state[tr, tc] == 0:
                    options.append((tr, tc))
            if not options:
                self.memory.pop()  # backtrack
                continue
            tr, tc = self._rng.choice(options)
            # Matrix coordinates of the two nodes are (2nr, 2nc) and (2tr, 2tc);
            # the passage between them sits at their midpoint.
            self.maze_map[nr + tr, nc + tc] = 0
            self.maze_state[tr, tc] = 1
            self.maze_map[2 * tr, 2 * tc] = 0
            self.memory.append((tr, tc))

        end_row = 2 * (node_rows - 1)
        end_col = 2 * (node_cols - 1)
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": [2 * start_node[0], 2 * start_node[1]],
            "end_point": [end_row, end_col],
        }
