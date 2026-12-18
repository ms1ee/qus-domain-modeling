"""Prim-style randomized maze generation driven by a wall-status tensor."""

import random
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    end_point_for,
    normalize_size,
    prepare_start_point,
    validate_size,
)

# Channel layout of the depth-5 wall_status vector per cell:
# 0 = visited flag, 1 = north wall, 2 = south wall, 3 = west wall, 4 = east wall
VISITED_CH = 0
WALL_CHANNELS: Dict[int, Tuple[int, int]] = {
    1: (-1, 0),
    2: (1, 0),
    3: (0, -1),
    4: (0, 1),
}
OPPOSITE_CHANNEL: Dict[int, int] = {1: 2, 2: 1, 3: 4, 4: 3}


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm."""

    def __init__(self, size, start_point: Optional[List[int]] = None,
                 rng: Optional[random.Random] = None) -> None:
        self.size: int = normalize_size(validate_size(size))
        self.start_point: List[int] = prepare_start_point(start_point, self.size)
        self.rng: random.Random = rng if rng is not None else random.Random()
        self.wall_status: np.ndarray = np.zeros((self.size, self.size, 5), dtype=np.uint8)
        self.memory: List[Tuple[int, int, int]] = []
        self.frontier: List[Tuple[int, int, int]] = []

    def _add_frontier_walls(self, r: int, c: int) -> None:
        """Push every wall of cell (r, c) that leads to an in-lattice cell."""
        n = self.size
        for channel, (dr, dc) in WALL_CHANNELS.items():
            nr, nc = r + 2 * dr, c + 2 * dc
            if 1 <= nr <= n - 2 and 1 <= nc <= n - 2 and self.wall_status[r, c, channel] == 1:
                self.frontier.append((r, c, channel))

    def generate(self) -> Dict:
        """Run Prim generation, convert the wall status to a maze matrix, and time it."""
        t0 = time.perf_counter()
        n = self.size
        self.wall_status.fill(0)
        self.wall_status[:, :, 1:] = 1
        self.memory = []
        self.frontier = []

        sr, sc = self.start_point
        self.wall_status[sr, sc, VISITED_CH] = 1
        self._add_frontier_walls(sr, sc)

        while self.frontier:
            idx = self.rng.randrange(len(self.frontier))
            self.frontier[idx], self.frontier[-1] = self.frontier[-1], self.frontier[idx]
            cr, cc, channel = self.frontier.pop()
            dr, dc = WALL_CHANNELS[channel]
            nr, nc = cr + 2 * dr, cc + 2 * dc
            if self.wall_status[nr, nc, VISITED_CH] == 1:
                continue
            # Open the wall between the two cells.
            self.wall_status[cr, cc, channel] = 0
            self.wall_status[nr, nc, OPPOSITE_CHANNEL[channel]] = 0
            self.wall_status[nr, nc, VISITED_CH] = 1
            self.memory.append((cr, cc, channel))
            self._add_frontier_walls(nr, nc)

        maze = self._to_maze_matrix()
        elapsed = time.perf_counter() - t0
        return {
            "maze_matrix": maze,
            "generation_time": elapsed,
            "start_point": [int(sr), int(sc)],
            "end_point": end_point_for(n),
        }

    def _to_maze_matrix(self) -> np.ndarray:
        """Convert visited cells and opened walls into the standard 0/1 maze."""
        n = self.size
        maze = np.ones((n, n), dtype=np.uint8)
        for r in range(1, n - 1, 2):
            for c in range(1, n - 1, 2):
                if self.wall_status[r, c, VISITED_CH] == 1:
                    maze[r, c] = 0
        for cr, cc, channel in self.memory:
            dr, dc = WALL_CHANNELS[channel]
            maze[cr + dr, cc + dc] = 0
        return maze
