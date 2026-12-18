"""Prim's algorithm based maze generation."""

import random

import numpy as np

from config import DIRECTIONS, PATH, WALL


def generate_prim_maze(rows, cols, start_cell=(0, 0), rng=None):
    """Generate a perfect maze with randomised Prim's algorithm.

    Args:
        rows: number of cell rows.
        cols: number of cell columns.
        start_cell: (row, col) cell index where growth starts.
        rng: optional random.Random instance.

    Returns:
        uint8 numpy array of shape (2*rows+1, 2*cols+1) with values 0/1.
    """
    rng = rng or random.Random()
    maze = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
    visited = np.zeros((rows, cols), dtype=bool)

    def add_walls(r, c, memory):
        # Record every wall leading from (r, c) to an unvisited cell.
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                memory.append(((r, c), (nr, nc)))

    sr, sc = start_cell
    visited[sr, sc] = True
    maze[2 * sr + 1, 2 * sc + 1] = PATH

    # memory: list of opened-candidate walls, each as (from_cell, to_cell).
    memory = []
    add_walls(sr, sc, memory)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        (ar, ac), (br, bc) = memory.pop()
        if visited[br, bc]:
            continue  # wall leads to an already-connected cell
        visited[br, bc] = True
        maze[ar + br + 1, ac + bc + 1] = PATH  # wall between the two cells
        maze[2 * br + 1, 2 * bc + 1] = PATH
        add_walls(br, bc, memory)
    return maze
