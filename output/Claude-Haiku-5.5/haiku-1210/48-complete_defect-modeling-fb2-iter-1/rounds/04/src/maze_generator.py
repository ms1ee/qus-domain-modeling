"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import (
    NEIGHBOR_OFFSETS,
    bfs_distances,
    is_integer,
    is_open_region_connected,
    normalize_algorithm,
    parse_coordinate,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import GENERATOR_ALGORITHMS, PATH, WALL
from maze_validator import MazeValidator

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


def _parse_size(size):
    """Return (rows, cols) from an int or a (rows, cols) pair; reject invalid sizes."""
    if is_integer(size):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list)) and len(size) == 2 and all(is_integer(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError(
            "size must be an integer or a (rows, cols) pair of integers, "
            f"got {size!r}."
        )
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols}).")
    return rows, cols


def _parse_start(start_point, rows, cols):
    """Return the requested start coordinate, defaulting to [0, 0]."""
    if start_point is None:
        return (0, 0)
    point = parse_coordinate(start_point, "start_point")
    if not (0 <= point[0] < rows and 0 <= point[1] < cols):
        raise ValueError(
            f"start_point {list(point)} is out of bounds for maze size ({rows}, {cols})."
        )
    return point


class MazeGenerator:
    """Generates perfect mazes and performs wall-removal post-processing."""

    def __init__(self):
        self.algorithm_name = None
        self.size = None
        self.start_point = None
        self.end_point = None
        self.memory = []
        self.generation_time = 0.0
        self.last_removed_walls = 0
        self._rng = random.Random()

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square maze) or (rows, cols) pair.
            start_point: [row, col] starting point; default [0, 0].
            seed: optional int for reproducible generation.

        Returns:
            dict with keys success, algorithm, maze_matrix (uint8 ndarray of 0/1),
            start_point, end_point ([row, col] lists), generation_time (seconds),
            size ([rows, cols]) and error (str or None). On failure maze_matrix
            is None and error describes the problem.
        """
        try:
            name = normalize_algorithm(algorithm, GENERATOR_ALGORITHMS)
            rows, cols = _parse_size(size)
            start = _parse_start(start_point, rows, cols)
            if seed is not None:
                if not is_integer(seed):
                    raise TypeError(f"seed must be an integer or None, got {seed!r}.")
                self._rng = random.Random(int(seed))
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        start_cell = (start[0] - start[0] % 2, start[1] - start[1] % 2)
        began = time.perf_counter()
        maze, order = GENERATORS[name](rows, cols, start_cell, self._rng)
        elapsed = time.perf_counter() - began

        grid = maze.tolist()
        distances = bfs_distances(grid, start_cell)
        end_cell = max(distances, key=lambda node: (distances[node], node[0], node[1]))

        self.algorithm_name = name
        self.size = (rows, cols)
        self.start_point = [start_cell[0], start_cell[1]]
        self.end_point = [end_cell[0], end_cell[1]]
        self.memory = order
        self.generation_time = elapsed
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [start_cell[0], start_cell[1]],
            "end_point": [end_cell[0], end_cell[1]],
            "generation_time": elapsed,
            "size": [rows, cols],
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open interior walls while keeping the maze connected.

        Args:
            maze_matrix: 2-D uint8 maze with values 0 (path) and 1 (wall).
            wall_count: number of walls to try to remove.

        Returns:
            A new uint8 maze matrix with up to wall_count walls removed.

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise TypeError(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}."
            )
        problems = MazeValidator().check_format(maze_matrix)
        if problems:
            raise ValueError("Invalid maze matrix: " + "; ".join(problems))
        if not is_integer(wall_count):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}.")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}.")
        if not is_open_region_connected(maze_matrix):
            raise ValueError("maze must be connected (all open cells reachable) before wall removal.")

        maze = maze_matrix.astype(np.uint8).copy()
        original_walls = int(np.count_nonzero(maze == WALL))
        rows, cols = maze.shape
        interior = np.argwhere(maze[1:-1, 1:-1] == WALL) + 1
        candidates = [(int(r), int(c)) for r, c in interior]
        self._rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            # Opening a wall next to an already-connected open cell keeps the
            # whole open region connected.
            if self._has_open_neighbor(maze, row, col):
                maze[row, col] = PATH
                removed += 1

        if not is_open_region_connected(maze):
            raise ValueError("wall removal produced a disconnected maze; aborting.")
        if original_walls - int(np.count_nonzero(maze == WALL)) != removed:
            raise ValueError("wall removal verification failed: wall count mismatch.")
        self.last_removed_walls = removed
        return maze

    @staticmethod
    def _has_open_neighbor(maze, row, col):
        rows, cols = maze.shape
        for d_row, d_col in NEIGHBOR_OFFSETS:
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH:
                return True
        return False

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
            "error": message,
        }
