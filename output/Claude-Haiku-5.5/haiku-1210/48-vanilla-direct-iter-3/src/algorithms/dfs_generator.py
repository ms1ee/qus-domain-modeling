"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from algorithms.common import DIRECTIONS


def generate_dfs_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with an iterative DFS.

    Args:
        rows: Maze matrix row count.
        cols: Maze matrix column count.
        start_point: (row, col) start on a cell position (even coordinates).
        rng: random.Random instance used for choices.

    Returns:
        (maze_map, statistics) where maze_map is a uint8 matrix of 0 (path)
        and 1 (wall).
    """
    if rows < 3 or cols < 3:
        raise ValueError("maze dimensions must be at least 3x3")
    sr, sc = start_point
    if sr % 2 or sc % 2:
        raise ValueError("start_point must have even coordinates to lie on a cell")

    # Matrix of the maze shape: 1 = wall, 0 = path.
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    # Visit status of each cell (cells sit at even coordinates).
    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    memory = [(sr, sc)]  # DFS stack of matrix coordinates
    maze_state[sr // 2, sc // 2] = 1
    maze_map[sr, sc] = 0
    carved = 1
    max_depth = 1
    backtracks = 0

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr // 2, nc // 2] == 0:
                options.append((dr, dc, nr, nc))
        if options:
            dr, dc, nr, nc = rng.choice(options)
            maze_map[r + dr, c + dc] = 0  # open the wall between the two cells
            maze_map[nr, nc] = 0
            maze_state[nr // 2, nc // 2] = 1
            memory.append((nr, nc))
            carved += 1
            max_depth = max(max_depth, len(memory))
        else:
            memory.pop()
            backtracks += 1

    statistics = {
        "cells": carved,
        "max_stack_depth": max_depth,
        "backtracks": backtracks,
    }
    return maze_map, statistics
