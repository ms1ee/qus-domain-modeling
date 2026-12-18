"""High-level maze generation facade and wall-removal post-processing."""

import time
import warnings

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import (
    check_maze,
    check_start_in_bounds,
    count_components,
    count_open,
    last_cell,
    normalize_algorithm,
    open_neighbor_count,
    resolve_size,
    to_point,
)
from config import DEFAULT_START_POINT, PATH, SUPPORTED_GENERATORS, WALL


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them."""

    def __init__(self):
        self._generators = {
            "dfs": dfs_generator.generate_maze,
            "prim": prim_generator.generate_maze,
        }

    def generate(self, algorithm, size, start_point=DEFAULT_START_POINT, seed=None):
        """Generate a maze.

        Returns a dict with keys:
          success, algorithm, maze_matrix (uint8 ndarray, 0 = path, 1 = wall),
          start_point ([row, col]), end_point ([row, col]),
          generation_time (seconds), statistics (dict), error (str or None).
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": None,
            "statistics": {},
            "error": None,
        }
        try:
            name = normalize_algorithm(algorithm, SUPPORTED_GENERATORS)
            height, width = resolve_size(size)
            start = to_point(start_point, "start_point")
            check_start_in_bounds(start, height, width)
            rng = np.random.default_rng(seed)
            began = time.perf_counter()
            maze = self._generators[name]((height, width), start, rng)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"unexpected generation error: {exc}"
            return result

        end = last_cell(height, width)
        open_cells = count_open(maze)
        result.update(
            success=True,
            algorithm=name,
            maze_matrix=maze,
            start_point=[start[0], start[1]],
            end_point=[end[0], end[1]],
            generation_time=elapsed,
            statistics={
                "generation_time_seconds": elapsed,
                "shape": [height, width],
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "algorithm": name,
            },
        )
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count interior walls while keeping connectivity.

        Only walls touching at least two open cells are candidates, so removals
        create passages instead of isolated stubs. After each tentative removal
        the number of connected regions is verified; any removal that would
        increase the region count is reverted.

        Invalid input never crashes the caller: a warning with a descriptive
        message is emitted and an unmodified copy of the maze is returned
        (an unusable maze_matrix yields an empty uint8 array).
        """
        try:
            maze = check_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            warnings.warn(f"remove_walls: invalid maze_matrix: {exc}")
            return np.zeros((0, 0), dtype=np.uint8)

        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            warnings.warn("remove_walls: wall_count must be an integer; no walls removed")
            return maze.copy()
        if wall_count < 0:
            warnings.warn("remove_walls: wall_count must be non-negative; no walls removed")
            return maze.copy()

        height, width = maze.shape
        result = maze.copy()
        if wall_count == 0:
            return result

        rng = np.random.default_rng(seed)
        candidates = [
            (r, c)
            for r in range(1, height - 1)
            for c in range(1, width - 1)
            if result[r, c] == WALL
        ]
        rng.shuffle(candidates)

        baseline = count_components(result)
        removed = 0
        for cell in candidates:
            if removed >= wall_count:
                break
            if open_neighbor_count(result, cell) < 2:
                continue
            result[cell] = PATH
            if count_components(result) > baseline:
                result[cell] = WALL
                continue
            removed += 1
        return result
