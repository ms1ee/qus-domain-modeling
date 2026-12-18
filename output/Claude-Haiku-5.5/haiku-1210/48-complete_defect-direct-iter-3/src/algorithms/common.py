"""Shared helpers for maze generation and pathfinding algorithms.

Coordinate convention: every coordinate is a [row, column] pair.
Maze cells live at even row/column indices; odd indices hold the passages
(or walls) between neighbouring cells during generation.
"""

import numpy as np

from config import MAX_MAZE_CELLS, PASSAGE, WALL

MOVES_4 = ((-1, 0), (1, 0), (0, -1), (0, 1))
CELL_STEP = 2


def normalize_size(size):
    """Convert a maze size specification into (rows, cols).

    Args:
        size: A positive integer (square maze) or a (rows, cols) pair.

    Returns:
        tuple[int, int]: Normalized dimensions.

    Raises:
        TypeError: If the size is not integer-valued.
        ValueError: If the size is non-positive, malformed or too large.
    """
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("maze size must be an integer or a (rows, cols) pair")
        rows, cols = size
    else:
        rows = cols = size

    for value in (rows, cols):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"maze size must be integer-valued, got {value!r}")
        if value <= 0:
            raise ValueError(f"maze size must be positive, got {value}")

    rows, cols = int(rows), int(cols)
    if rows * cols > MAX_MAZE_CELLS:
        raise ValueError(
            f"maze size {rows}x{cols} exceeds the limit of {MAX_MAZE_CELLS} cells"
        )
    return rows, cols


def normalize_point(point, rows, cols, name="point"):
    """Validate a [row, column] coordinate against maze bounds.

    Args:
        point: Any 2-element sequence of integers.
        rows: Number of rows in the maze.
        cols: Number of columns in the maze.
        name: Label used in error messages.

    Returns:
        list[int]: The coordinate as [row, column].

    Raises:
        ValueError: If the point is missing, malformed, non-integer or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must be provided as [row, column]")
    try:
        row, col = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}") from None
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(row), int(col)
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return [row, col]


def snap_to_cell(point):
    """Move a coordinate onto the cell lattice (even row and column indices)."""
    row, col = point
    return [row - row % CELL_STEP, col - col % CELL_STEP]


def default_end_point(rows, cols):
    """Return the bottom-right cell of the maze as [row, column]."""
    return [((rows - 1) // CELL_STEP) * CELL_STEP, ((cols - 1) // CELL_STEP) * CELL_STEP]


def new_wall_grid(rows, cols):
    """Create a maze matrix where every cell is a wall."""
    return np.full((rows, cols), WALL, dtype=np.uint8)


def cell_neighbors(row, col, rows, cols):
    """Yield in-bounds neighbouring cells two steps away (lattice neighbours)."""
    for d_row, d_col in MOVES_4:
        n_row = row + CELL_STEP * d_row
        n_col = col + CELL_STEP * d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield n_row, n_col


def carve_between(grid, row_a, col_a, row_b, col_b):
    """Open the wall between two adjacent cells and the target cell itself."""
    grid[(row_a + row_b) // 2, (col_a + col_b) // 2] = PASSAGE
    grid[row_b, col_b] = PASSAGE


def prepare_search(maze_matrix, start_point, end_point):
    """Validate solver inputs and return normalized data.

    Returns:
        tuple: (uint8 maze grid, start tuple, end tuple)

    Raises:
        ValueError: On any invalid matrix or coordinate.
    """
    try:
        grid = np.asarray(maze_matrix)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from None
    if grid.size == 0:
        raise ValueError("maze matrix is empty")
    if grid.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {grid.ndim} dimension(s)")
    if grid.dtype != np.bool_ and not np.issubdtype(grid.dtype, np.number):
        raise ValueError(f"maze matrix must contain numeric values, got dtype {grid.dtype}")
    if not np.isin(grid, (PASSAGE, WALL)).all():
        raise ValueError("maze matrix values must be 0 (passage) or 1 (wall)")

    rows, cols = grid.shape
    start = normalize_point(start_point, rows, cols, "start_point")
    end = normalize_point(end_point, rows, cols, "end_point")
    grid = grid.astype(np.uint8)
    if grid[start[0], start[1]] != PASSAGE:
        raise ValueError(f"start_point {start} is a wall")
    if grid[end[0], end[1]] != PASSAGE:
        raise ValueError(f"end_point {end} is a wall")
    return grid, (start[0], start[1]), (end[0], end[1])


def passable_neighbors(grid, row, col):
    """Yield 4-directional neighbouring passage cells as (row, col) tuples."""
    rows, cols = grid.shape
    for d_row, d_col in MOVES_4:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == PASSAGE:
            yield (n_row, n_col)


def reconstruct_path(parents, start, end):
    """Rebuild the path from start to end using parent pointers.

    Returns:
        list[list[int]]: Path as [row, column] coordinates, or [] if unreachable.
    """
    if end not in parents:
        return []
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def make_result(path, explored, elapsed):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(path),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
