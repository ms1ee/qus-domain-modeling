"""Prim-style maze generation.

A growing set of visited cells is maintained. The walls bordering visited
cells are kept in a memory list; a random wall is picked, and if it leads to
an unvisited cell, the wall is opened and the new cell joins the set.
"""

import numpy as np

from config import PASSABLE, WALL

from .common import iter_cell_neighbors


def generate_prim_maze(rows, cols, start_cell, rng):
    """Generate a maze with Prim's randomised algorithm.

    Args:
        rows: Number of matrix rows.
        cols: Number of matrix columns.
        start_cell: ``(row, col)`` even-indexed cell where growth begins.
        rng: A ``random.Random`` instance used for random choices.

    Returns:
        numpy.ndarray: uint8 matrix with values 0 (path) and 1 (wall).
    """
    shape = (rows, cols)
    maze = np.full(shape, WALL, dtype=np.uint8)
    maze_state = np.zeros(shape, dtype=bool)  # visited-cell flags
    memory = []  # candidate walls as (wall_position, target_cell)

    def add_walls(cell):
        for wall, target in iter_cell_neighbors(cell, shape):
            if not maze_state[target]:
                memory.append((wall, target))

    maze_state[start_cell] = True
    maze[start_cell] = PASSABLE
    add_walls(start_cell)

    while memory:
        index = rng.randrange(len(memory))
        memory[index], memory[-1] = memory[-1], memory[index]
        wall, target = memory.pop()
        if maze_state[target]:
            continue
        maze[wall] = PASSABLE
        maze[target] = PASSABLE
        maze_state[target] = True
        add_walls(target)
    return maze
