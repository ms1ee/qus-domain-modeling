"""Prim-style maze generator using a list of frontier walls."""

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


def _frontier(cell, shape, visited):
    """Return candidate walls (wall_r, wall_c, target_r, target_c) around cell."""
    cr, cc = cell
    walls = []
    for dr, dc in DIRECTIONS:
        tr, tc = cr + 2 * dr, cc + 2 * dc
        if is_cell((tr, tc), shape) and not visited[tr, tc]:
            walls.append((cr + dr, cc + dc, tr, tc))
    return walls


class PrimGenerator:
    """Generates perfect mazes with randomized Prim's algorithm."""

    name = "prim"

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols); each dimension must be at least 3.
            start_point: [row, col] starting position (default [0, 0]).
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys maze_matrix (uint8 ndarray, 0/1), start_point,
            end_point (both [row, col] lists) and generation_time (seconds).
        """
        started = time.perf_counter()
        rows, cols = parse_size(size)
        shape = (rows, cols)
        raw_start = (0, 0) if start_point is None else normalize_point(start_point, "start_point")
        check_in_bounds(raw_start, shape, "start_point")
        start = snap_to_cell(raw_start, shape)
        rng = random.Random(seed)

        maze_map = np.ones(shape, dtype=np.uint8)   # wall status
        visited = np.zeros(shape, dtype=np.uint8)   # visit flags

        maze_map[start] = 0
        visited[start] = 1
        memory = _frontier(start, shape, visited)   # recorded walls to open

        while memory:
            index = rng.randrange(len(memory))
            memory[index], memory[-1] = memory[-1], memory[index]
            wr, wc, tr, tc = memory.pop()
            if visited[tr, tc]:
                continue
            maze_map[wr, wc] = 0
            maze_map[tr, tc] = 0
            visited[tr, tc] = 1
            memory.extend(_frontier((tr, tc), shape, visited))

        end = end_cell(shape)
        elapsed = time.perf_counter() - started
        return {
            "maze_matrix": maze_map,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
        }
