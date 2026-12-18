"""Maze generation facade and post-processing (wall removal)."""

import numbers
import random
import time

import numpy as np

from algorithms.common import DIRECTIONS, ensure_maze, farthest_cell, parse_point
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import get_config

GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}


class MazeGenerator:
    """Generates perfect mazes and performs wall-removal post-processing."""

    def supported_algorithms(self):
        """Return the supported generation algorithm names."""
        return list(GENERATORS.keys())

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int, or [rows, cols]. Matrix shape of the maze.
            start_point: [row, col] starting coordinate (default [0, 0]).
                Odd coordinates are snapped down to the enclosing cell.
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, error, algorithm, size, maze_matrix (uint8 0/1),
            start_point, end_point, generation_time and statistics.
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
        }
        try:
            key = self._normalize_algorithm(algorithm)
            rows, cols = self._normalize_size(size)
            start = self._normalize_start(start_point, rows, cols)
            rng = self._make_rng(seed)

            t0 = time.perf_counter()
            maze, stats = GENERATORS[key](rows, cols, start, rng)
            elapsed = time.perf_counter() - t0

            maze = maze.astype(np.uint8, copy=False)
            end = farthest_cell((maze == 0).tolist(), start)
            result.update(
                {
                    "success": True,
                    "algorithm": key,
                    "size": (rows, cols),
                    "maze_matrix": maze,
                    "start_point": [start[0], start[1]],
                    "end_point": [end[0], end[1]],
                    "generation_time": elapsed,
                    "statistics": stats,
                }
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            result["error"] = f"unexpected error during maze generation: {exc}"
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is only opened if the newly opened cell touches an existing
        open cell, which guarantees that no open region is cut off or created.
        Border walls are never removed.

        Args:
            maze_matrix: 2-D 0/1 maze matrix.
            wall_count: number of walls to remove.
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with the walls removed.

        Raises:
            ValueError: for invalid maze or wall_count.
        """
        maze = ensure_maze(maze_matrix)
        count = self._normalize_wall_count(wall_count)
        rng = self._make_rng(seed)

        result = np.array(maze, dtype=np.uint8, copy=True)
        rows, cols = result.shape
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if result[r, c] == 1
        ]
        rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= count:
                break
            if not self._has_open_neighbor(result, r, c):
                continue  # would create an isolated open cell
            result[r, c] = 0
            removed += 1
        return result

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _has_open_neighbor(maze, r, c):
        rows, cols = maze.shape
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
                return True
        return False

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in GENERATORS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; choose from {list(GENERATORS)}"
            )
        return algorithm.strip().lower()

    @staticmethod
    def _normalize_size(size):
        if isinstance(size, (list, tuple, np.ndarray)):
            dims = list(size)
            if len(dims) != 2:
                raise ValueError("size must be an int or a [rows, cols] pair")
        else:
            dims = [size, size]
        for dim in dims:
            if isinstance(dim, bool) or not isinstance(dim, numbers.Integral):
                raise ValueError(f"maze size must be an integer, got {dim!r}")
        rows, cols = int(dims[0]), int(dims[1])
        cfg = get_config()
        lo = int(cfg.get("min_maze_size", 3))
        hi = int(cfg.get("max_maze_size", 1001))
        for name, value in (("rows", rows), ("cols", cols)):
            if value < 0:
                raise ValueError(f"negative maze size is not allowed ({name}={value})")
            if value < lo:
                raise ValueError(f"maze size too small ({name}={value}, minimum {lo})")
            if value > hi:
                raise ValueError(f"maze size too large ({name}={value}, maximum {hi})")
        return rows, cols

    @staticmethod
    def _normalize_start(start_point, rows, cols):
        if start_point is None:
            start_point = get_config().get("default_start_point", [0, 0])
        r, c = parse_point(start_point, (rows, cols), "start_point")
        return r - r % 2, c - c % 2

    @staticmethod
    def _make_rng(seed):
        if seed is None:
            seed = get_config().get("random_seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, numbers.Integral)):
            raise ValueError(f"seed must be an integer or None, got {seed!r}")
        return random.Random(seed)

    @staticmethod
    def _normalize_wall_count(wall_count):
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        return int(wall_count)
