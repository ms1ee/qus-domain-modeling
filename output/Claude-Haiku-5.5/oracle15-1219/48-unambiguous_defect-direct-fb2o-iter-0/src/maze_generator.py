"""Maze generation facade and wall-removal post-processing."""

import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, MOVES, PATH, WALL
from maze_validator import coerce_matrix, count_components, parse_point


def _normalize_algorithm(algorithm):
    if not isinstance(algorithm, str):
        return None
    key = algorithm.strip().lower()
    return key if key in ("dfs", "prim") else None


def _parse_size(size):
    """Return (rows, cols) as odd integers; raises ValueError on bad input."""
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list)) and len(size) == 2:
        values = []
        for v in size:
            if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
                raise ValueError("size components must be integers")
            values.append(int(v))
        rows, cols = values
    else:
        raise ValueError("size must be an integer or a (rows, cols) pair")
    for label, v in (("rows", rows), ("cols", cols)):
        if v < MIN_MAZE_SIZE:
            raise ValueError(f"size {label} must be >= {MIN_MAZE_SIZE}, got {v}")
        if v > MAX_MAZE_SIZE:
            raise ValueError(f"size {label} must be <= {MAX_MAZE_SIZE}, got {v}")
    if rows % 2 == 0:
        rows += 1  # mazes use odd dimensions so cells sit on even indices
    if cols % 2 == 0:
        cols += 1
    return rows, cols


class MazeGenerator:
    """Generates mazes and performs wall removal."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self.last_removed = 0
        self.last_components = None

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); even values are increased by one.
            start_point: [row, col], default [0, 0].

        Returns dict with keys:
            success, error, algorithm, maze_matrix, start_point, end_point,
            generation_time, size
        """
        t0 = time.perf_counter()
        name = _normalize_algorithm(algorithm)
        if name is None:
            return self._failure(f"unsupported algorithm {algorithm!r}; use 'dfs' or 'prim'")
        try:
            rows, cols = _parse_size(size)
        except ValueError as exc:
            return self._failure(f"invalid size: {exc}")

        if start_point is None:
            start_point = [0, 0]
        try:
            sr, sc = parse_point(start_point)
        except ValueError as exc:
            return self._failure(f"invalid start_point: {exc}")
        if not (0 <= sr < rows and 0 <= sc < cols):
            return self._failure(
                f"start_point {[sr, sc]} is out of bounds for maze shape {rows}x{cols}"
            )

        generator = generate_dfs_maze if name == "dfs" else generate_prim_maze
        maze, start_used = generator(rows, cols, (sr, sc), self._rng)
        end_point = [rows - 1, cols - 1]
        elapsed = time.perf_counter() - t0

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [int(start_used[0]), int(start_used[1])],
            "end_point": end_point,
            "generation_time": elapsed,
            "size": [rows, cols],
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove wall cells from a maze.

        A wall is only removed when it touches an open cell, so the number of
        connected open regions never increases (connectivity is preserved).

        Args:
            maze_matrix: 2-D numeric array of 0/1 values.
            wall_count: number of walls to attempt to remove (>= 0).

        Returns:
            New uint8 maze matrix. Attributes last_removed and
            last_components describe the result.

        Raises:
            ValueError for invalid inputs.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        arr, errors = coerce_matrix(maze_matrix)
        if errors:
            raise ValueError("invalid maze_matrix: " + "; ".join(errors))

        arr = arr.copy()
        rows, cols = arr.shape
        components_before = count_components(arr)
        candidates = np.argwhere(arr == WALL)
        order = self._rng.permutation(len(candidates))

        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = int(candidates[idx][0]), int(candidates[idx][1])
            touches_open = False
            for dr, dc in MOVES:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and arr[nr, nc] == PATH:
                    touches_open = True
                    break
            if not touches_open:
                continue
            arr[r, c] = PATH
            removed += 1

        components_after = count_components(arr)
        if components_after > components_before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        self.last_removed = removed
        self.last_components = components_after
        return arr

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
