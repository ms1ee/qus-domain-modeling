"""Depth-first search maze generation (recursive backtracker, iterative form)."""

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


def generate_dfs_maze(size, start_point=(0, 0), seed=None):
    """Generate a perfect maze with DFS.

    Args:
        size: int or (rows, columns) maze dimensions.
        start_point: [row, column] starting position (default [0, 0]).
            Positions at odd coordinates are snapped to the cell that contains them.
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys:
            maze_matrix: numpy.ndarray uint8 with values 0 (path) and 1 (wall).
            start_point: [row, column] start coordinate in the maze.
            end_point: [row, column] coordinate of the cell farthest from the start.
            generation_time: seconds spent generating.
            algorithm: "dfs".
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

    memory = [start_cell]
    while memory:
        current = memory[-1]
        unvisited = [n for n in neighbors4(current, cell_shape) if not visited[n]]
        if not unvisited:
            memory.pop()
            continue
        nxt = rng.choice(unvisited)
        visited[nxt] = True
        carve_passage(maze, current, nxt)
        depth[nxt] = depth[current] + 1
        if depth[nxt] > depth[farthest]:
            farthest = nxt
        memory.append(nxt)

    return {
        "maze_matrix": maze,
        "start_point": cell_to_pixel(start_cell),
        "end_point": cell_to_pixel(farthest),
        "generation_time": time.perf_counter() - began,
        "algorithm": "dfs",
    }
