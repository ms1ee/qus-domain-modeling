"""Maze generation facade: DFS/PRIM generation, start-point control and wall removal."""

import random
import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.grid_utils import (
    check_maze_matrix,
    count_components,
    find_removable_walls,
    layout_for_size,
    normalize_point,
    parse_size,
)
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, SUPPORTED_GENERATORS, normalize_algorithm_name


class MazeGenerator:
    """Generates perfect mazes and performs post-processing wall removal.

    Notes:
        * The requested size is adjusted to odd matrix dimensions
          (rows -> 2*ceil(rows/2)-1); the actual shape is returned as "shape".
        * The start point is given in matrix coordinates [row, col]. If it does
          not lie on a logical cell, it is snapped down to the nearest cell
          (even row/column). The snapped point is returned as "start_point".
        * The end point is the bottom-right logical cell.
    """

    GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] start coordinate, default [0, 0].
            seed: optional integer for reproducible output.

        Returns:
            dict with keys:
                success (bool), error (str or None),
                maze_matrix (numpy.ndarray uint8, values 0/1, or None),
                start_point ([row, col] or None), end_point ([row, col] or None),
                generation_time (float seconds), algorithm (str), shape (tuple).
        """
        try:
            name = normalize_algorithm_name(algorithm, SUPPORTED_GENERATORS)
            rows, cols = parse_size(size)
            cell_rows, cell_cols, height, width = layout_for_size(rows, cols)
            if start_point is None:
                start_point = DEFAULT_START_POINT
            start = normalize_point(start_point, (height, width), "start_point")
            if seed is not None and (
                isinstance(seed, bool) or not isinstance(seed, (int, np.integer))
            ):
                raise TypeError("seed must be an integer or None")
            rng = random.Random(seed)
            start_cell = (start[0] // 2, start[1] // 2)

            began = time.perf_counter()
            maze_map, _ = self.GENERATORS[name](cell_rows, cell_cols, start_cell, rng)
            elapsed = time.perf_counter() - began
        except Exception as exc:  # any failure is reported, never crashes the caller
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": None,
                "shape": None,
            }

        return {
            "success": True,
            "error": None,
            "maze_matrix": maze_map.astype(np.uint8),
            "start_point": [2 * start_cell[0], 2 * start_cell[1]],
            "end_point": [height - 1, width - 1],
            "generation_time": elapsed,
            "algorithm": name,
            "shape": (height, width),
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove wall cells to create loops in the maze.

        Only walls whose opposite neighbours are both open are removed, so the
        connectivity of the maze is preserved. Exactly `wall_count` walls are
        removed (the requirement allows a ±1 tolerance).

        Args:
            maze_matrix: uint8 maze matrix (0 path, 1 wall). Not modified.
            wall_count: number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray: optimized uint8 maze matrix.

        Raises:
            TypeError / ValueError for invalid inputs or when too few walls are removable.
        """
        check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        wall_count = int(wall_count)

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        components_before = count_components(maze)
        candidates = find_removable_walls(maze)
        if wall_count > len(candidates):
            raise ValueError(
                f"only {len(candidates)} removable walls are available; "
                f"requested {wall_count}"
            )

        rng = random.Random(seed)
        rng.shuffle(candidates)
        selected = candidates[:wall_count]
        for row, col in selected:
            maze[row, col] = 0

        removed = int(np.count_nonzero(maze_matrix == 1) - np.count_nonzero(maze == 1))
        if removed != wall_count:
            raise RuntimeError(f"expected to remove {wall_count} walls, removed {removed}")
        if count_components(maze) > components_before:
            raise RuntimeError("wall removal broke maze connectivity")
        return maze
