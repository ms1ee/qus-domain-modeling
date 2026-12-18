"""Maze generation (DFS and Prim) and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.bfs_solver import reachable_cells
from config import (
    DFS_DEFAULT_START,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    PRIM_DEFAULT_START,
)
from maze_validator import normalize_point


class MazeGenerator:
    """Generates mazes and post-processes them."""

    GENERATORS = {
        "dfs": dfs_generator.generate_dfs_maze,
        "prim": prim_generator.generate_prim_maze,
    }
    DEFAULT_START = {"dfs": DFS_DEFAULT_START, "prim": PRIM_DEFAULT_START}
    # Parity of the cell indices: DFS nodes at even indices, Prim cells at odd.
    PARITY = {"dfs": 0, "prim": 1}

    def generate(self, algorithm, size, start_point=None, seed=None, wall_removal=0):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols) pair, at least 3 and at most MAX_MAZE_SIZE.
            start_point: [row, col] starting point. Defaults to [0, 0] for DFS and
                [1, 1] for Prim. Coordinates on the wrong grid parity are snapped
                to the nearest valid cell (reported via ``start_adjusted``).
            seed: Optional integer seed for reproducible output.
            wall_removal: Number of walls to remove after generation.

        Returns:
            dict: ``success``, ``error``, ``algorithm``, ``maze_matrix``
            (numpy.ndarray: uint8 for DFS, int32 for Prim), ``start_point``,
            ``end_point`` ([row, col]), ``generation_time`` (seconds), ``size``,
            ``start_adjusted``.
        """
        try:
            alg = self._normalize_algorithm(algorithm)
            rows, cols = self._normalize_size(size)
            start, adjusted = self._resolve_start(alg, start_point, rows, cols)
            end = self._end_point(alg, start, rows, cols)
            rng = random.Random(seed)

            t0 = time.perf_counter()
            maze = self.GENERATORS[alg](
                (rows, cols), (start[0], start[1]), rng
            )
            elapsed = time.perf_counter() - t0

            if wall_removal:
                maze = self.remove_walls(maze, wall_removal, seed=seed)

            return {
                "success": True,
                "error": None,
                "algorithm": alg,
                "maze_matrix": maze,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "generation_time": float(elapsed),
                "size": [rows, cols],
                "start_adjusted": adjusted,
            }
        except Exception as exc:  # return a meaningful error instead of crashing
            return {
                "success": False,
                "error": str(exc),
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "size": None,
                "start_adjusted": False,
            }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove walls that lie between two adjacent path cells.

        Only interior walls with path cells on opposite sides are candidates.
        Removing such a wall never disconnects the maze; connectivity is
        verified after the removals.

        Args:
            maze_matrix: 2D integer numpy array (0 = path, 1 = wall).
            wall_count: Number of walls to remove (the result removes exactly
                this many, or all candidates if fewer exist).
            seed: Optional integer seed.

        Returns:
            numpy.ndarray: A new matrix with the selected walls set to 0.

        Raises:
            ValueError: On invalid input (wrong type, shape, values or wall_count).
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise ValueError("maze_matrix must be a numpy.ndarray")
        if maze_matrix.ndim != 2 or maze_matrix.size == 0:
            raise ValueError("maze_matrix must be a non-empty 2D array")
        if maze_matrix.dtype.kind not in "biu":
            raise ValueError(f"unsupported maze data type {maze_matrix.dtype}")
        if not np.isin(maze_matrix, [0, 1]).all():
            raise ValueError("maze_matrix may only contain 0 and 1 values")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = np.array(maze_matrix, copy=True)
        rows, cols = result.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != 1:
                    continue
                vertical = result[r - 1, c] == 0 and result[r + 1, c] == 0
                horizontal = result[r, c - 1] == 0 and result[r, c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))

        if wall_count == 0 or not candidates:
            return result

        rng = random.Random(seed)
        rng.shuffle(candidates)
        to_remove = candidates[: int(wall_count)]
        for r, c in to_remove:
            result[r, c] = 0

        # Verify connectivity: all path cells that were reachable from the anchor
        # before the removal must still be reachable.
        path_cells = np.argwhere(maze_matrix == 0)
        if len(path_cells) > 0:
            anchor = (int(path_cells[0][0]), int(path_cells[0][1]))
            before = reachable_cells(maze_matrix, anchor)
            after = reachable_cells(result, anchor)
            if not before.issubset(after):
                raise RuntimeError("wall removal broke maze connectivity")
        return result

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str) or algorithm.lower() not in MazeGenerator.GENERATORS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {sorted(MazeGenerator.GENERATORS)}"
            )
        return algorithm.lower()

    @staticmethod
    def _normalize_size(size):
        if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
            rows = cols = int(size)
        else:
            try:
                values = list(size)
            except TypeError as exc:
                raise ValueError("size must be an int or a (rows, cols) pair") from exc
            if len(values) != 2 or not all(
                isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in values
            ):
                raise ValueError("size must be an int or a (rows, cols) pair of integers")
            rows, cols = int(values[0]), int(values[1])
        for value in (rows, cols):
            if value < 0:
                raise ValueError(f"maze size must not be negative, got {value}")
            if value < MIN_MAZE_SIZE:
                raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {value}")
            if value > MAX_MAZE_SIZE:
                raise ValueError(f"maze size must be at most {MAX_MAZE_SIZE}, got {value}")
        return rows, cols

    @staticmethod
    def _snap(value, parity):
        if value % 2 == parity:
            return value
        if parity == 0:
            return value - 1
        return value - 1 if value > 0 else value + 1

    def _resolve_start(self, alg, start_point, rows, cols):
        raw = self.DEFAULT_START[alg] if start_point is None else start_point
        row, col = normalize_point(raw, "start_point")
        if not (0 <= row < rows and 0 <= col < cols):
            raise ValueError(
                f"start point {[row, col]} is out of bounds for maze size {rows}x{cols}"
            )
        parity = self.PARITY[alg]
        new_row = self._snap(row, parity)
        new_col = self._snap(col, parity)
        return (new_row, new_col), (new_row, new_col) != (row, col)

    def _end_point(self, alg, start, rows, cols):
        """Choose the grid corner farthest (Manhattan) from the start point."""
        parity = self.PARITY[alg]
        first = 0 if parity == 0 else 1
        last_r = rows - 1 if (rows - 1) % 2 == parity else rows - 2
        last_c = cols - 1 if (cols - 1) % 2 == parity else cols - 2
        corners = [(first, first), (first, last_c), (last_r, first), (last_r, last_c)]
        return max(corners, key=lambda p: abs(p[0] - start[0]) + abs(p[1] - start[1]))
