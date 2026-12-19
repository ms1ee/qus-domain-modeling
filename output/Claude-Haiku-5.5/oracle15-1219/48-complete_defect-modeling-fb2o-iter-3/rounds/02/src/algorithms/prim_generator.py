"""Prim's algorithm maze generation using a list of candidate walls."""

import random
import time

import numpy as np

from config import WALL
from algorithms.common import (
    normalize_size,
    normalize_point,
    cell_grid_shape,
    cell_to_pixel,
    resolve_start_cell,
    carve_cell,
    carve_passage,
    neighbors4,
)


def generate_prim_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with randomized Prim's algorithm.

    Args:
        size: int or (rows, columns) maze dimensions.
        start_point: [row, column] starting position (default [0, 0]).
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8 0/1), start_point, end_point,
        generation_time and algorithm ("prim").
    """
    began = time.perf_counter()
    rows, cols = normalize_size(size)
    start = normalize_point(start_point, (rows, cols), "start_point")
    rng = random.Random(seed)

    cell_shape = cell_grid_shape(rows, cols)
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    visited = np.zeros(cell_shape, dtype=bool)
    start_cell = resolve_start_cell(start, cell_shape)

    visited[start_cell] = True
    carve_cell(maze, start_cell)
    depth = {start_cell: 0}
    farthest = start_cell

    # memory holds opened-wall candidates as (inside_cell, outside_cell) pairs
    memory = []

    def add_walls(cell):
        for nb in neighbors4(cell, cell_shape):
            if not visited[nb]:
                memory.append((cell, nb))

    add_walls(start_cell)
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        inside, outside = memory.pop()
        if visited[outside]:
            continue
        visited[outside] = True
        carve_passage(maze, inside, outside)
        depth[outside] = depth[inside] + 1
        if depth[outside] > depth[farthest]:
            farthest = outside
        add_walls(outside)

    return {
        "maze_matrix": maze,
        "start_point": cell_to_pixel(start_cell),
        "end_point": cell_to_pixel(farthest),
        "generation_time": time.perf_counter() - began,
        "algorithm": "prim",
    }
