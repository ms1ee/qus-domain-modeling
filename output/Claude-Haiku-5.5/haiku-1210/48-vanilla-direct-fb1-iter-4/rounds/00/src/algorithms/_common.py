"""Shared helpers for maze representation, generation, search and validation.

Maze representation: a 2-D numpy array of dtype uint8 where 0 is a path and 1 is
a wall. Coordinates are always [row, column]. Generated mazes use a cell grid
where cell (i, j) lives at matrix position (2i, 2j); odd positions between cells
are passages or walls.
"""

from collections import deque

import numpy as np

CELL_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def ensure_maze_array(maze_matrix):
    """Return maze_matrix as a non-empty 2-D integer array with values 0/1.

    Raises ValueError with a descriptive message when the input is invalid.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # pragma: no cover - defensive
            raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
        raise ValueError(f"maze_matrix must have an integer data type, got {arr.dtype}")
    if not np.all((arr == 0) | (arr == 1)):
        raise ValueError("maze_matrix contains values other than 0 and 1")
    return arr


def parse_point(point, shape, name="point"):
    """Validate a [row, col] coordinate against a matrix shape and return a (row, col) tuple."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, col] sequence")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, col] sequence") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, col], got {len(items)}")
    row, col = items
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(row), int(col)
    height, width = shape
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({height}, {width})"
        )
    return row, col


def normalize_size(size):
    """Return (rows, cols) positive ints from an int or (rows, cols) pair."""
    if isinstance(size, (tuple, list)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        rows, cols = size
    else:
        rows = cols = size
    values = []
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"maze size {name} must be an integer, got {value!r}")
        if value < 1:
            raise ValueError(f"maze size {name} must be positive, got {value}")
        values.append(int(value))
    return values[0], values[1]


def grid_dimensions(height, width):
    """Return the number of cells (rows, cols) that fit in a height x width maze."""
    return (height + 1) // 2, (width + 1) // 2


def new_wall_matrix(height, width):
    """Return a fully walled uint8 matrix."""
    return np.ones((height, width), dtype=np.uint8)


def carve_cell(maze, cell):
    """Open the matrix position of a cell."""
    maze[2 * cell[0], 2 * cell[1]] = 0


def carve_passage(maze, cell_a, cell_b):
    """Open the wall position between two adjacent cells."""
    row = cell_a[0] + cell_b[0]
    col = cell_a[1] + cell_b[1]
    maze[row, col] = 0


def resolve_start_cell(start_point, height, width):
    """Map a matrix start point to the containing cell.

    Returns (cell, matrix_point) where matrix_point is the [row, col] of the cell
    in the generated maze.
    """
    row, col = parse_point(start_point, (height, width), "start_point")
    cell = (row // 2, col // 2)
    return cell, [2 * cell[0], 2 * cell[1]]


def matrix_end_point(cell_rows, cell_cols):
    """Return the [row, col] of the bottom-right cell of the generated maze."""
    return [2 * (cell_rows - 1), 2 * (cell_cols - 1)]


def iter_open_neighbors(grid, row, col):
    """Yield in-bounds orthogonal neighbours that are passable in a nested list grid."""
    height = len(grid)
    width = len(grid[0])
    for dr, dc in CELL_DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < height and 0 <= nc < width and grid[nr][nc]:
            yield (nr, nc)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and points for a search.

    Returns (passable, start, end) where passable is a boolean numpy array.
    Raises ValueError with a descriptive message on invalid input.
    """
    arr = ensure_maze_array(maze_matrix)
    start = parse_point(start_point, arr.shape, "start_point")
    end = parse_point(end_point, arr.shape, "end_point")
    passable = arr == 0
    if not passable[start]:
        raise ValueError(f"start_point {list(start)} lies on a wall")
    if not passable[end]:
        raise ValueError(f"end_point {list(end)} lies on a wall")
    return passable, start, end


def reconstruct_path(parents, start, end):
    """Rebuild the list of (row, col) tuples from start to end using parent links."""
    path = [end]
    node = end
    while node != start:
        node = parents[node]
        path.append(node)
    path.reverse()
    return path


def make_result(found, path, explored, search_time, error=None):
    """Build the standard solver result dictionary.

    path_length is the number of coordinates on the path (start and end included).
    """
    coords = [[int(r), int(c)] for r, c in path] if found else []
    return {
        "found_solution": bool(found),
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": len(coords),
        "search_time": float(search_time),
        "error": error,
    }


def count_components(passable):
    """Count connected components of passable cells (4-connectivity)."""
    grid = np.asarray(passable, dtype=bool).tolist()
    height = len(grid)
    width = len(grid[0]) if height else 0
    seen = [[False] * width for _ in range(height)]
    count = 0
    for r in range(height):
        for c in range(width):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                queue = deque([(r, c)])
                while queue:
                    cr, cc = queue.popleft()
                    for nr, nc in iter_open_neighbors(grid, cr, cc):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            queue.append((nr, nc))
    return count


def is_reachable(passable, start, end):
    """Return True when end can be reached from start through passable cells."""
    grid = np.asarray(passable, dtype=bool).tolist()
    if start == end:
        return True
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in iter_open_neighbors(grid, node[0], node[1]):
            if nb == end:
                return True
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False
