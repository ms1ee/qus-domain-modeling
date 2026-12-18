"""Prim's algorithm maze generation based on a wall-status matrix."""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import coerce_point, validate_size

Wall = Tuple[int, int, int, int]  # (node_row, node_col, d_row, d_col)
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PrimGenerator:
    """Generates perfect mazes with Prim's randomized algorithm.

    Each node has a depth-3 status vector stored in ``wall_status_matrix``:
        [0] visited flag
        [1] east wall open flag
        [2] south wall open flag
    The west and north walls are derived from the neighbours' east/south
    flags, so all four walls of every node are represented.

    Nodes sit at odd matrix coordinates. Output matrix: int32, 0 = path, 1 = wall.
    """

    name = "prim"

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self.memory: List[Wall] = []  # opened walls
        self.wall_status_matrix: Optional[np.ndarray] = None

    def generate(self, size, start_point=None) -> Dict[str, object]:
        """Generate a maze.

        Args:
            size: (rows, cols) or single int; minimum 3 in each dimension.
            start_point: [row, column] in matrix coordinates, default [1, 1].
                Snapped to the nearest node position.

        Returns:
            dict with keys maze_matrix (int32 ndarray), start_point, end_point.
        """
        rows, cols = validate_size(size, minimum=3)
        node_rows = (rows - 1) // 2
        node_cols = (cols - 1) // 2
        if node_rows < 1 or node_cols < 1:
            raise ValueError("size is too small for PRIM generation; minimum is 3x3")

        if start_point is None:
            start_point = (1, 1)
        sr, sc = coerce_point(start_point, "start_point")
        if not (0 <= sr < rows and 0 <= sc < cols):
            raise ValueError(
                f"start_point [{sr}, {sc}] is out of bounds for maze of shape ({rows}, {cols})"
            )
        start_node = (
            min(max((sr - 1) // 2, 0), node_rows - 1),
            min(max((sc - 1) // 2, 0), node_cols - 1),
        )

        self.wall_status_matrix = np.zeros((node_rows, node_cols, 3), dtype=np.uint8)
        visited = self.wall_status_matrix[:, :, 0]
        self.memory = []

        visited[start_node] = 1
        frontier: List[Wall] = self._frontier_walls(start_node, node_rows, node_cols, visited)

        while frontier:
            idx = self._rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            nr, nc, dr, dc = frontier.pop()
            tr, tc = nr + dr, nc + dc
            if visited[tr, tc]:
                continue
            self._open_wall(nr, nc, dr, dc)
            self.memory.append((nr, nc, dr, dc))
            visited[tr, tc] = 1
            frontier.extend(self._frontier_walls((tr, tc), node_rows, node_cols, visited))

        maze = self._to_maze(rows, cols, node_rows, node_cols)
        end_row = 2 * (node_rows - 1) + 1
        end_col = 2 * (node_cols - 1) + 1
        return {
            "maze_matrix": maze,
            "start_point": [2 * start_node[0] + 1, 2 * start_node[1] + 1],
            "end_point": [end_row, end_col],
        }

    @staticmethod
    def _frontier_walls(node, node_rows: int, node_cols: int, visited: np.ndarray) -> List[Wall]:
        """Walls from ``node`` leading to unvisited in-bounds neighbours."""
        nr, nc = node
        walls: List[Wall] = []
        for dr, dc in DIRECTIONS:
            tr, tc = nr + dr, nc + dc
            if 0 <= tr < node_rows and 0 <= tc < node_cols and not visited[tr, tc]:
                walls.append((nr, nc, dr, dc))
        return walls

    def _open_wall(self, nr: int, nc: int, dr: int, dc: int) -> None:
        """Record that the wall between (nr, nc) and its neighbour is open."""
        status = self.wall_status_matrix
        if (dr, dc) == (0, 1):
            status[nr, nc, 1] = 1
        elif (dr, dc) == (0, -1):
            status[nr, nc - 1, 1] = 1
        elif (dr, dc) == (1, 0):
            status[nr, nc, 2] = 1
        else:
            status[nr - 1, nc, 2] = 1

    def _to_maze(self, rows: int, cols: int, node_rows: int, node_cols: int) -> np.ndarray:
        """Convert the wall-status matrix into a standard 0/1 maze matrix."""
        maze = np.ones((rows, cols), dtype=np.int32)
        status = self.wall_status_matrix
        for nr in range(node_rows):
            for nc in range(node_cols):
                maze[2 * nr + 1, 2 * nc + 1] = 0
                if status[nr, nc, 1]:
                    maze[2 * nr + 1, 2 * nc + 2] = 0
                if status[nr, nc, 2]:
                    maze[2 * nr + 2, 2 * nc + 1] = 0
        return maze
