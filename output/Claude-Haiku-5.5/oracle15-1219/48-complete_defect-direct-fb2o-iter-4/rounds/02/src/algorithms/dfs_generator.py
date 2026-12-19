"""Depth-first-search maze generator (iterative recursive backtracker)."""

import random
import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    check_in_bounds,
    end_cell,
    is_cell,
    normalize_point,
    parse_size,
    snap_to_cell,
)


class DFSGenerator:
    """Generates perfect mazes by randomized depth-first search."""

    name = "dfs"

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols); each dimension must be at least 3.
            start_point: [row, col] starting position (default [0, 0]).
                Positions that are not passable cells are snapped to the
                nearest passable cell.
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys maze_matrix (uint8 ndarray, 0/1), start_point,
            end_point (both [row, col] lists) and generation_time (seconds).

        Raises:
            TypeError / ValueError on invalid size or start point.
        """
        started = time.perf_counter()
        rows, cols = parse_size(size)
        shape = (rows, cols)
        raw_start = (0, 0) if start_point is None else normalize_point(start_point, "start_point")
        check_in_bounds(raw_start, shape, "start_point")
        start = snap_to_cell(raw_start, shape)
        rng = random.Random(seed)

        maze_map = np.ones(shape, dtype=np.uint8)      # maze shape: 1 = wall
        maze_state = np.zeros(shape, dtype=np.uint8)   # visit status

        memory = [start]  # DFS state stack
        maze_map[start] = 0
        maze_state[start] = 1

        while memory:
            cr, cc = memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                tr, tc = cr + 2 * dr, cc + 2 * dc
                if is_cell((tr, tc), shape) and maze_state[tr, tc] == 0:
                    options.append((dr, dc, tr, tc))
            if options:
                dr, dc, tr, tc = rng.choice(options)
                maze_map[cr + dr, cc + dc] = 0   # open the wall between cells
                maze_map[tr, tc] = 0
                maze_state[tr, tc] = 1
                memory.append((tr, tc))
            else:
                memory.pop()  # backtrack

        end = end_cell(shape)
        elapsed = time.perf_counter() - started
        return {
            "maze_matrix": maze_map,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
        }
