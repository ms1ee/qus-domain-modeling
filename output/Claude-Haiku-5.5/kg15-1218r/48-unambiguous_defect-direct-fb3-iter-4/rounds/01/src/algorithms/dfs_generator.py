"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from algorithms.common import carve_between
from config import DIRECTIONS, PATH, WALL


def generate_dfs(rows, cols, start_cell=(0, 0), rng=None):
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: number of cell rows.
        cols: number of cell columns.
        start_cell: (row, col) cell index where generation begins.
        rng: optional random.Random instance.

    Returns:
        (maze_map, stats): maze_map is a (2*rows+1, 2*cols+1) uint8 matrix with
        values 0 (path) and 1 (wall); stats is a dict of generation statistics.
    """
    rng = rng if rng is not None else random.Random()
    # maze_map: the maze shape; maze_state: visit status of each cell
    maze_map = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    s_row, s_col = start_cell
    memory = [(s_row, s_col)]  # DFS stack of visited cells
    maze_state[s_row, s_col] = 1
    maze_map[2 * s_row + 1, 2 * s_col + 1] = PATH
    memory_peak = 1
    carved = 0

    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in DIRECTIONS:
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                candidates.append((n_row, n_col))
        if not candidates:
            memory.pop()
            continue
        n_row, n_col = rng.choice(candidates)
        carve_between(maze_map, row, col, n_row, n_col)
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))
        carved += 1
        memory_peak = max(memory_peak, len(memory))

    stats = {
        "cells": rows * cols,
        "passages_carved": carved,
        "memory_peak": memory_peak,
    }
    return maze_map, stats
