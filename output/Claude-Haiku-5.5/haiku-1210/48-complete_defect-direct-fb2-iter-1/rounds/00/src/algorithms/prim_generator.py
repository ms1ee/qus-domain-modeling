"""Prim's algorithm based maze generation."""

import random
from typing import List, Tuple

import numpy as np

from algorithms.grid_utils import CELL_STEPS, prepare_grid


def _add_frontier_walls(cell: Tuple[int, int], rows: int, cols: int,
                        memory: List[Tuple[Tuple[int, int], Tuple[int, int]]]) -> None:
    """Append every wall adjacent to ``cell`` as (wall_position, target_cell)."""
    r, c = cell
    for dr, dc in CELL_STEPS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            memory.append(((r + dr // 2, c + dc // 2), (nr, nc)))


def generate_prim_maze(rows: int, cols: int, start_point: Tuple[int, int], rng: random.Random) -> np.ndarray:
    """Generate a perfect maze using Prim's algorithm.

    ``memory`` holds the opened-frontier walls. A random wall is picked; if its
    target cell is still unvisited the wall and cell are opened and the new
    cell's walls join the frontier. This guarantees a connected maze.

    Returns:
        uint8 matrix with values 0 (path) and 1 (wall).
    """
    maze, start_cell = prepare_grid(rows, cols, start_point)
    visited = np.zeros((rows, cols), dtype=bool)
    visited[start_cell[0], start_cell[1]] = True
    memory: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
    _add_frontier_walls(start_cell, rows, cols, memory)

    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        wall, target = memory.pop()
        tr, tc = target
        if visited[tr, tc]:
            continue
        wr, wc = wall
        maze[wr, wc] = 0
        maze[tr, tc] = 0
        visited[tr, tc] = True
        _add_frontier_walls(target, rows, cols, memory)
    return maze
