"""High-level maze generation facade and wall-removal post-processing."""

import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.grid_utils import (
    check_point_in_bounds,
    connect_point_to_maze,
    count_components,
    parse_point,
    to_maze_array,
)
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_GENERATION_START,
    DFS_DTYPE,
    MIN_MAZE_DIMENSION,
    PATH_VALUE,
    PRIM_DTYPE,
    SUPPORTED_GENERATORS,
    WALL_VALUE,
)


def parse_size(size):
    """Parse a maze size given as an int (square) or a (rows, cols) pair.

    Raises:
        ValueError: if the size is not integral or is below the minimum dimension.
    """
    if isinstance(size, (bool, np.bool_)) or size is None:
        raise ValueError(f"invalid maze size {size!r}: expected an integer or [rows, cols]")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            items = list(size)
        except TypeError as exc:
            raise ValueError(f"invalid maze size {size!r}: expected an integer or [rows, cols]") from exc
        if len(items) != 2:
            raise ValueError(f"invalid maze size {size!r}: expected exactly two dimensions")
        for value in items:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"invalid maze size {size!r}: dimensions must be integers")
        rows, cols = int(items[0]), int(items[1])
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"invalid maze size {rows}x{cols}: each dimension must be at least "
            f"{MIN_MAZE_DIMENSION} (negative or tiny sizes are not allowed)"
        )
    return rows, cols


class MazeGenerator:
    """Generates mazes with DFS or Prim and performs wall-removal post-processing."""

    def __init__(self, seed=None):
        """Create a generator; seed makes results reproducible."""
        self._rng = np.random.default_rng(seed)

    @staticmethod
    def _default_end(rows, cols, start):
        """Pick the bottom-right node as the default end point (different from start)."""
        er = ((rows - 1) // 2) * 2
        ec = ((cols - 1) // 2) * 2
        for candidate in ((er, ec), (0, ec), (er, 0), (0, 0)):
            if candidate != start:
                return candidate
        return (0, 0)

    def generate(self, algorithm, size, start_point=None, end_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or [rows, cols].
            start_point: [row, col]; defaults to [0,0] (DFS) or [1,1] (PRIM).
            end_point: [row, col]; defaults to the bottom-right node.

        Returns:
            dict with success, error, algorithm, maze_matrix (numpy.ndarray),
            start_point, end_point, generation_time (seconds) and size.
            On failure success is False, maze_matrix is None and error explains why.
        """
        algo = str(algorithm).lower() if algorithm is not None else ""
        try:
            if algo not in SUPPORTED_GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; "
                    f"choose from {SUPPORTED_GENERATORS}"
                )
            rows, cols = parse_size(size)
            default_start = DEFAULT_GENERATION_START[algo]
            start = parse_point(default_start if start_point is None else start_point, "start_point")
            check_point_in_bounds(start, (rows, cols), "start_point")
            if end_point is None:
                end = self._default_end(rows, cols, start)
            else:
                end = parse_point(end_point, "end_point")
                check_point_in_bounds(end, (rows, cols), "end_point")
            if end == start:
                raise ValueError("start_point and end_point must be different cells")

            begin = time.perf_counter()
            if algo == "dfs":
                maze = generate_dfs_maze(rows, cols, start, self._rng)
                dtype = DFS_DTYPE
            else:
                maze = generate_prim_maze(rows, cols, start, self._rng)
                dtype = PRIM_DTYPE
            connect_point_to_maze(maze, start)
            connect_point_to_maze(maze, end)
            elapsed = time.perf_counter() - begin

            maze = maze.astype(dtype)
            return {
                "success": True,
                "error": None,
                "algorithm": algo,
                "maze_matrix": maze,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "generation_time": elapsed,
                "size": [rows, cols],
            }
        except ValueError as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": algo,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": None,
                "size": None,
            }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls that separate two path cells.

        A wall is removable when it is not on the border and has path cells on
        two opposite sides. The number removed is min(wall_count, candidates),
        so it matches the requested count exactly whenever enough candidates exist.

        Args:
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            wall_count: number of walls to remove (non-negative integer).

        Returns:
            numpy.ndarray (uint8) with the selected walls opened.

        Raises:
            ValueError: for invalid maze matrices or wall counts.
        """
        arr = to_maze_array(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        out = arr.copy()
        if arr.shape[0] < 3 or arr.shape[1] < 3:
            return out

        interior = arr[1:-1, 1:-1] == WALL_VALUE
        vertical_open = (arr[:-2, 1:-1] == PATH_VALUE) & (arr[2:, 1:-1] == PATH_VALUE)
        horizontal_open = (arr[1:-1, :-2] == PATH_VALUE) & (arr[1:-1, 2:] == PATH_VALUE)
        mask = interior & (vertical_open | horizontal_open)
        rows_idx, cols_idx = np.nonzero(mask)
        candidates = list(zip((rows_idx + 1).tolist(), (cols_idx + 1).tolist()))

        count = min(int(wall_count), len(candidates))
        if count == 0:
            return out
        chosen = self._rng.choice(len(candidates), size=count, replace=False)
        for idx in chosen:
            r, c = candidates[int(idx)]
            out[r, c] = PATH_VALUE

        # Removing walls never splits regions; verify this invariant.
        if count_components(out) > count_components(arr):
            return arr.copy()
        return out
