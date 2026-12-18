"""Prim-style randomized maze generation."""

import numpy as np

from algorithms.common import DIRECTIONS


def generate_prim_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with a randomized Prim's algorithm.

    Each cell is represented by a depth-5 vector:
        [visited_flag, wall_up, wall_down, wall_left, wall_right]
    where wall flags are 1 when the wall is present.

    Args:
        rows: Maze matrix row count.
        cols: Maze matrix column count.
        start_point: (row, col) start on a cell position (even coordinates).
        rng: random.Random instance used for choices.

    Returns:
        (maze_matrix, statistics) where maze_matrix is a uint8 matrix of 0/1.
    """
    if rows < 3 or cols < 3:
        raise ValueError("maze dimensions must be at least 3x3")
    sr, sc = start_point
    if sr % 2 or sc % 2:
        raise ValueError("start_point must have even coordinates to lie on a cell")

    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2
    cell_state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_state[:, :, 1:] = 1  # every wall starts closed

    memory = []  # frontier walls: (cell_row, cell_col, direction_index)
    max_frontier = 0
    opened = 0

    def mark_visited(i, j):
        cell_state[i, j, 0] = 1
        for d, (dr, dc) in enumerate(DIRECTIONS):
            ni, nj = i + dr, j + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not cell_state[ni, nj, 0]:
                memory.append((i, j, d))

    si, sj = sr // 2, sc // 2
    mark_visited(si, sj)
    visited_count = 1

    while memory:
        max_frontier = max(max_frontier, len(memory))
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, d = memory.pop()
        dr, dc = DIRECTIONS[d]
        ni, nj = ci + dr, cj + dc
        if cell_state[ni, nj, 0]:
            continue  # stale frontier wall
        # Open the wall shared by both cells (wall index = direction + 1).
        cell_state[ci, cj, d + 1] = 0
        cell_state[ni, nj, (d ^ 1) + 1] = 0
        opened += 1
        mark_visited(ni, nj)
        visited_count += 1

    # Convert the wall-status matrix into the standard maze format.
    maze = np.ones((rows, cols), dtype=np.uint8)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze[2 * i, 2 * j] = 0
            if i + 1 < cell_rows and cell_state[i, j, 2] == 0:
                maze[2 * i + 1, 2 * j] = 0
            if j + 1 < cell_cols and cell_state[i, j, 4] == 0:
                maze[2 * i, 2 * j + 1] = 0

    statistics = {
        "cells": visited_count,
        "walls_opened": opened,
        "max_frontier_size": max_frontier,
    }
    return maze, statistics
