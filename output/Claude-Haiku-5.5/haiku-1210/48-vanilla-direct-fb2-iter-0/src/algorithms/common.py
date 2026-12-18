"""Shared grid utilities for generators, solvers, validator and analysis.

Conventions:
    * Coordinates are [row, column] pairs.
    * Mazes are 2D numpy arrays where 0 is a path cell and 1 is a wall.
    * Open-cell grids are lists of lists of booleans (True = path) for fast access.
"""

from collections import deque

import numpy as np

from config import MAX_MAZE_DIMENSION

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_coord(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence [row, col]")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence [row, col]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, col], got {len(items)}")
    coord = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coord.append(int(value))
    return (coord[0], coord[1])


def to_list(coord):
    """Return a coordinate as a [row, col] list of Python ints."""
    return [int(coord[0]), int(coord[1])]


def check_maze_array(maze_matrix):
    """Validate a maze matrix for algorithm use and return it.

    Raises ValueError with a descriptive message on failure.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.integer) or dtype == np.bool_):
        raise ValueError(f"maze matrix must contain integer values, got dtype {dtype}")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got shape {maze_matrix.shape}")
    if maze_matrix.size == 0:
        raise ValueError("maze matrix is empty")
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall)")
    return maze_matrix


def to_open_grid(maze):
    """Convert a maze matrix into a list of lists where True marks a path cell."""
    return (np.asarray(maze) == 0).tolist()


def check_point_on_maze(maze, point, name="point"):
    """Validate that a point is inside the maze and lies on a path cell."""
    coord = to_coord(point, name)
    rows, cols = maze.shape
    r, c = coord
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"{name} {list(coord)} is out of bounds for maze of shape {rows}x{cols}")
    if int(maze[r, c]) != 0:
        raise ValueError(f"{name} {list(coord)} is a wall; it must be a path cell (0)")
    return coord


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search. Returns (maze, start, end)."""
    maze = check_maze_array(maze_matrix)
    start = check_point_on_maze(maze, start_point, "start point")
    end = check_point_on_maze(maze, end_point, "end point")
    return maze, start, end


def open_neighbors(open_grid, node):
    """Yield the 4-connected open neighbours of a node."""
    r, c = node
    rows = len(open_grid)
    cols = len(open_grid[0])
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_grid[nr][nc]:
            yield (nr, nc)


def reconstruct_path(parents, end):
    """Rebuild a start-to-end path from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append(to_list(node))
        node = parents[node]
    path.reverse()
    return path


def build_search_result(algorithm, found, parents, end, explored, elapsed):
    """Assemble the common solver result dictionary."""
    path = reconstruct_path(parents, end) if found else []
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path) - 1 if found else 0,
        "search_time": float(elapsed),
    }


def bfs_distances(open_grid, start):
    """Return a dict mapping every reachable node to its shortest distance from start."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(open_grid, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_components(open_grid):
    """Count connected regions formed by open cells."""
    rows = len(open_grid)
    cols = len(open_grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if open_grid[r][c] and not seen[r][c]:
                components += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nb in open_neighbors(open_grid, node):
                        if not seen[nb[0]][nb[1]]:
                            seen[nb[0]][nb[1]] = True
                            stack.append(nb)
    return components


def find_farthest_node(open_grid, start):
    """Return the reachable node farthest (in steps) from start."""
    dist = bfs_distances(open_grid, start)
    best = max(dist.items(), key=lambda kv: (kv[1], -kv[0][0], -kv[0][1]))
    return best[0]


def normalize_size(size):
    """Normalize a size argument (int or (rows, cols)) into (rows, cols)."""
    if isinstance(size, bool):
        raise ValueError("size must be a positive integer or a pair (rows, cols)")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = list(size)
        if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in values):
            raise ValueError("size must be a positive integer or a pair (rows, cols)")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise ValueError("size must be a positive integer or a pair (rows, cols)")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows > MAX_MAZE_DIMENSION or cols > MAX_MAZE_DIMENSION:
        raise ValueError(f"maze dimension must not exceed {MAX_MAZE_DIMENSION - 1}")
    return rows, cols


def cell_grid_shape(rows, cols):
    """Number of logical cells along each axis. Cells sit at even maze indices."""
    return (rows + 1) // 2, (cols + 1) // 2


def normalize_generation_start(start_point, rows, cols):
    """Validate a generation start point and snap it onto the cell lattice.

    Returns the maze coordinate (row, col) of the cell used as the start.
    Odd-indexed positions are snapped down to the enclosing cell.
    """
    if start_point is None:
        start_point = (0, 0)
    r, c = to_coord(start_point, "start point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"start point {[r, c]} is out of bounds for maze of shape {rows}x{cols}")
    return 2 * (r // 2), 2 * (c // 2)
