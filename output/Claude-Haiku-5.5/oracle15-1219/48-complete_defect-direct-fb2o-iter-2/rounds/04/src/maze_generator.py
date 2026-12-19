"""Maze generation facade and post-processing (wall removal)."""

import random
import time

import numpy as np

from config import (
    DEFAULT_START_POINT,
    DIRECTIONS,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    PATH,
    SUPPORTED_GENERATORS,
    WALL,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from maze_validator import check_matrix, flood_fill, is_fully_connected, parse_coordinate


def parse_size(size):
    """Parse a size given as an int or a (height, width) pair.

    Returns:
        ((height, width), None) or (None, error_message).
    """
    if isinstance(size, (bool, np.bool_)):
        return None, "size must be an integer or a (height, width) pair"
    if isinstance(size, (int, np.integer)):
        height = width = int(size)
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        values = list(size)
        for value in values:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                return None, "size values must be integers"
        height, width = int(values[0]), int(values[1])
    else:
        return None, "size must be an integer or a (height, width) pair"

    if height <= 0 or width <= 0:
        return None, f"size must be positive, got ({height}, {width})"
    if height < MIN_MAZE_SIZE or width < MIN_MAZE_SIZE:
        return None, f"size must be at least {MIN_MAZE_SIZE}, got ({height}, {width})"
    if height > MAX_MAZE_SIZE or width > MAX_MAZE_SIZE:
        return None, f"size must not exceed {MAX_MAZE_SIZE}, got ({height}, {width})"
    return (height, width), None


def _snap_to_cell(value, limit):
    """Move an index onto a cell position (odd index) inside an odd-sized grid."""
    if value % 2 == 1:
        return value
    if value + 1 <= limit - 2:
        return value + 1
    return value - 1


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls from existing mazes."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=DEFAULT_START_POINT, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (height, width). Even dimensions are generated one
                larger internally and cropped back to the requested size.
            start_point: [row, column] starting position. It is snapped to the
                nearest carved cell position if needed.
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, error, algorithm, maze_matrix (uint8, 0 open /
            1 wall), start_point, end_point, generation_time (seconds).
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

        if not isinstance(algorithm, str) or algorithm.strip().lower() not in SUPPORTED_GENERATORS:
            result["error"] = (
                f"unsupported algorithm {algorithm!r}; choose one of {list(SUPPORTED_GENERATORS)}"
            )
            return result
        algo = algorithm.strip().lower()
        result["algorithm"] = algo

        dims, error = parse_size(size)
        if error is not None:
            result["error"] = error
            return result
        height, width = dims

        start, error = parse_coordinate(start_point, "start_point")
        if error is not None:
            result["error"] = error
            return result
        if not (0 <= start[0] < height and 0 <= start[1] < width):
            result["error"] = (
                f"start_point {list(start)} is out of bounds for maze of size {height}x{width}"
            )
            return result

        odd_h = height if height % 2 == 1 else height + 1
        odd_w = width if width % 2 == 1 else width + 1
        sr = _snap_to_cell(start[0], odd_h)
        sc = _snap_to_cell(start[1], odd_w)

        rng = random.Random(seed) if seed is not None else self._rng
        generator = generate_dfs_maze if algo == "dfs" else generate_prim_maze

        try:
            began = time.perf_counter()
            maze_map, _state = generator(odd_h, odd_w, (sr, sc), rng)
            elapsed = time.perf_counter() - began
        except Exception as exc:  # never crash the caller
            result["error"] = f"generation failed: {exc}"
            return result

        maze = np.ascontiguousarray(maze_map[:height, :width], dtype=np.uint8)
        end_r = height - 1 if (height - 1) % 2 == 1 else height - 2
        end_c = width - 1 if (width - 1) % 2 == 1 else width - 2

        result.update({
            "success": True,
            "maze_matrix": maze,
            "start_point": [sr, sc],
            "end_point": [end_r, end_c],
            "generation_time": elapsed,
        })
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls that touch open cells.

        Removing a wall next to an existing open cell never disconnects the
        maze, and the result is verified after removal.

        Args:
            maze_matrix: numpy.ndarray with 0 (open) and 1 (wall).
            wall_count: number of walls to remove (non-negative integer).

        Returns:
            numpy.ndarray (uint8) with the walls removed. The number actually
            removed is stored in self.last_removed_count.

        Raises:
            ValueError / TypeError with a descriptive message for invalid input.
        """
        errors = check_matrix(maze_matrix)
        if errors:
            raise ValueError(f"invalid maze matrix: {errors[0]}")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        self.last_removed_count = 0
        if wall_count == 0:
            return maze

        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze == WALL))
        original_connected = is_fully_connected(maze)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL and any(
                    maze[r + dr, c + dc] == PATH for dr, dc in DIRECTIONS
                ):
                    candidates.append((r, c))
        self._rng.shuffle(candidates)

        removed = 0
        for r, c in candidates[: int(wall_count)]:
            maze[r, c] = PATH
            removed += 1

        walls_after = int(np.count_nonzero(maze == WALL))
        if walls_before - walls_after != removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if original_connected and not is_fully_connected(maze):
            raise RuntimeError("wall removal verification failed: maze became disconnected")

        self.last_removed_count = removed
        return maze
