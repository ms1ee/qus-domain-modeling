"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import (
    check_maze_array,
    flood_fill,
    normalize_algorithm_name,
    normalize_point,
    validate_size,
)
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import DEFAULT_START_POINT, PATH, SUPPORTED_GENERATORS, WALL, DIRECTIONS

_GENERATORS = {"dfs": generate_dfs, "prim": generate_prim}


class MazeGenerator:
    """Generates mazes and post-processes them by removing walls."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per dimension, an int or [rows, cols].
            start_point: [row, col] in matrix coordinates (default [0, 0]); it is
                snapped to the centre of the containing maze cell.
            seed: optional random seed for reproducible mazes.

        Returns:
            dict with success, algorithm, maze_matrix (uint8, values 0/1),
            start_point, end_point, generation_time, stats and error.
        """
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "stats": {},
            "error": None,
        }
        try:
            name = normalize_algorithm_name(algorithm)
            if name not in SUPPORTED_GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; choose from {', '.join(SUPPORTED_GENERATORS)}"
                )
            rows, cols = validate_size(size)
            if start_point is None:
                start_point = list(DEFAULT_START_POINT)
            s_row_m, s_col_m = normalize_point(
                start_point, (2 * rows + 1, 2 * cols + 1), "start_point"
            )
            start_cell = (min(s_row_m // 2, rows - 1), min(s_col_m // 2, cols - 1))

            rng = random.Random(seed)
            t0 = time.perf_counter()
            maze, stats = _GENERATORS[name](rows, cols, start_cell, rng)
            elapsed = time.perf_counter() - t0

            result.update(
                success=True,
                algorithm=name,
                maze_matrix=maze,
                start_point=[2 * start_cell[0] + 1, 2 * start_cell[1] + 1],
                end_point=[2 * rows - 1, 2 * cols - 1],
                generation_time=elapsed,
                stats=stats,
            )
        except Exception as exc:  # noqa: BLE001 - facade must never crash
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls that separate two open cells.

        Removing walls never disconnects an open maze, but the connectivity is
        verified before and after the removal.

        Args:
            maze_matrix: original maze matrix (0 path, 1 wall).
            wall_count: number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with walls removed.

        Raises:
            ValueError: on invalid input, a disconnected maze, or when no wall
            can be removed while wall_count > 0.
        """
        grid, error = check_maze_array(maze_matrix)
        if error is not None:
            raise ValueError(error)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be a non-negative integer")
        if wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")
        wall_count = int(wall_count)

        cells = grid.tolist()
        open_cells = [(r, c) for r in range(len(cells)) for c in range(len(cells[0])) if cells[r][c] == PATH]
        if not open_cells:
            raise ValueError("maze contains no open cells")
        if len(flood_fill(cells, open_cells[0])) != len(open_cells):
            raise ValueError("input maze is disconnected; wall removal aborted")

        if wall_count == 0:
            return grid.copy()

        rows, cols = grid.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if cells[r][c] != WALL:
                    continue
                open_neighbours = sum(
                    1 for dr, dc in DIRECTIONS if cells[r + dr][c + dc] == PATH
                )
                if open_neighbours >= 2:
                    candidates.append((r, c))
        if not candidates:
            raise ValueError("no removable walls found in this maze")

        rng = random.Random(seed)
        rng.shuffle(candidates)
        walls_before = int(np.sum(grid == WALL))
        result = grid.copy()
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if result[r, c] == WALL:
                result[r, c] = PATH
                removed += 1

        walls_after = int(np.sum(result == WALL))
        if walls_after != walls_before - removed:
            raise RuntimeError("wall removal verification failed")
        new_cells = result.tolist()
        new_open = [(r, c) for r in range(rows) for c in range(cols) if new_cells[r][c] == PATH]
        if len(flood_fill(new_cells, new_open[0])) != len(new_open):
            raise RuntimeError("maze became disconnected during wall removal")
        return result.astype(np.uint8)
