"""High-level maze generation API with post-processing (wall removal)."""

import time

import numpy as np

from algorithms.common import (
    WALL,
    PATH,
    count_components,
    open_neighbors,
    to_list_point,
    to_point,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, MIN_MAZE_SIZE, SUPPORTED_GENERATORS
from maze_validator import to_binary_matrix

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


def _is_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool)


class MazeGenerator:
    """Generates perfect mazes and removes walls to create loops."""

    def __init__(self, seed=None):
        self._seed = seed
        self.last_removed_count = 0
        self.last_error = None

    @staticmethod
    def _empty_result(algorithm):
        return {
            "success": False,
            "error": None,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_GENERATORS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {', '.join(SUPPORTED_GENERATORS)}"
            )
        return algorithm.lower()

    @staticmethod
    def _parse_size(size):
        if isinstance(size, (list, tuple)) and len(size) == 2:
            dims = list(size)
        elif _is_int(size):
            dims = [size, size]
        else:
            raise TypeError("size must be an integer or a pair (rows, cols)")
        for dim in dims:
            if not _is_int(dim):
                raise TypeError("maze size values must be integers")
        rows, cols = int(dims[0]), int(dims[1])
        if rows < 0 or cols < 0:
            raise ValueError(f"maze size must not be negative, got {rows}x{cols}")
        if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}, "
                f"got {rows}x{cols}"
            )
        return rows, cols

    @staticmethod
    def _parse_start(start_point, rows, cols):
        """Validate the requested start point and return it as (row, col)."""
        raw = DEFAULT_START_POINT if start_point is None else start_point
        r, c = to_point(raw)
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"start point {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
            )
        return (r, c)

    @staticmethod
    def _connect_start(maze, raw, snapped):
        """Open the requested start and carve an L-shaped corridor to its cell.

        The corridor runs vertically from raw to the snapped cell row, then
        horizontally to the snapped cell column. Every opened position connects
        to the previously opened one, so the maze stays connected.
        """
        r, c = raw
        tr, tc = snapped
        for x in range(min(r, tr), max(r, tr) + 1):
            maze[x, c] = PATH
        for y in range(min(c, tc), max(c, tc) + 1):
            maze[tr, y] = PATH

    @staticmethod
    def _connect_end(maze, rows, cols):
        """Open the bottom-right corner and attach it to the cell grid.

        For odd dimensions the corner is itself a cell. For even dimensions the
        corner lies outside the cell grid; it is attached to an adjacent cell
        (and, when both dimensions are even, through one extra passage). This
        adds no loops and keeps the maze connected.
        """
        r, c = rows - 1, cols - 1
        maze[r, c] = PATH
        if rows % 2 == 0 and cols % 2 == 0:
            maze[r - 1, c] = PATH

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); minimum 3.
            start_point: [row, col] start point, default [0, 0]. The returned
                start_point is exactly the requested coordinate; the start is
                always open in the maze. The end point is always the
                bottom-right corner [rows-1, cols-1], which is open.
            seed: optional random seed for reproducible mazes.

        Returns:
            dict with keys success, error, maze_matrix (uint8 0/1 ndarray),
            start_point, end_point ([row, col] lists), generation_time (s).
        """
        result = self._empty_result(algorithm)
        try:
            name = self._normalize_algorithm(algorithm)
            rows, cols = self._parse_size(size)
            raw = self._parse_start(start_point, rows, cols)
            snapped = (raw[0] - raw[0] % 2, raw[1] - raw[1] % 2)
            rng = np.random.default_rng(seed if seed is not None else self._seed)
            begin = time.perf_counter()
            maze_map, _ = GENERATORS[name]((rows, cols), snapped, rng)
            maze_map = maze_map.astype(np.uint8)
            if raw != snapped:
                self._connect_start(maze_map, raw, snapped)
            self._connect_end(maze_map, rows, cols)
            elapsed = time.perf_counter() - begin
            end = (rows - 1, cols - 1)
            result.update(
                success=True,
                maze_matrix=maze_map,
                start_point=to_list_point(raw),
                end_point=to_list_point(end),
                generation_time=float(elapsed),
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove up to wall_count interior walls.

        Pass 1 prefers walls with at least two open neighbours (these create
        loops). Pass 2 removes any remaining interior wall with at least one
        open neighbour (a dead-end spur), so the requested count is reached
        whenever enough interior walls exist. A wall with no open neighbour is
        never removed, since that would create an isolated region. The final
        component count is verified against the original. The input matrix is
        not modified.

        Returns:
            A new uint8 maze matrix, or None when the input is invalid (the
            reason is stored in self.last_error). The number of walls actually
            removed is stored in self.last_removed_count.
        """
        self.last_error = None
        self.last_removed_count = 0
        try:
            matrix = to_binary_matrix(maze_matrix)
            if not _is_int(wall_count):
                raise TypeError("wall_count must be an integer")
            if wall_count < 0:
                raise ValueError("wall_count must not be negative")
        except (TypeError, ValueError) as exc:
            self.last_error = str(exc)
            return None

        rows, cols = matrix.shape
        original_components = count_components(matrix)
        result = matrix.copy()
        candidates = [
            (int(r), int(c))
            for r, c in np.argwhere(result == WALL)
            if 0 < r < rows - 1 and 0 < c < cols - 1
        ]
        rng = np.random.default_rng(seed if seed is not None else self._seed)
        rng.shuffle(candidates)

        removed = 0
        for min_neighbors in (2, 1):
            for r, c in candidates:
                if removed >= wall_count:
                    break
                if result[r, c] != WALL:
                    continue
                if len(open_neighbors(result, (r, c))) < min_neighbors:
                    continue
                result[r, c] = PATH
                removed += 1
            if removed >= wall_count:
                break

        if count_components(result) > original_components:
            # Verification failed; return the unmodified copy.
            self.last_error = "wall removal would disconnect the maze"
            return matrix.copy()

        self.last_removed_count = removed
        return result
