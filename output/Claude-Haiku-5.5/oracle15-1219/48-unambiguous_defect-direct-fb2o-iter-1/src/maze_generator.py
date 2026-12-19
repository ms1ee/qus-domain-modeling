"""Maze generation facade and wall-removal post-processing."""

import time

import numpy as np

import config
from algorithms import dfs_generator, prim_generator
from maze_validator import coerce_maze, is_connected, normalize_algorithm, to_point

GENERATORS = {
    "dfs": dfs_generator.generate,
    "prim": prim_generator.generate,
}


def parse_size(size):
    """Parse a maze size given as an int or (rows, cols) pair.

    Returns:
        (rows, cols) tuple of ints.

    Raises:
        TypeError: If size has an invalid type.
        ValueError: If dimensions are non-positive or too large.
    """
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        values = []
        for value in size:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise TypeError("maze size dimensions must be integers")
            values.append(int(value))
        rows, cols = values
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair")

    if rows < config.MIN_MAZE_SIZE or cols < config.MIN_MAZE_SIZE:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    if rows > config.MAX_MAZE_SIZE or cols > config.MAX_MAZE_SIZE:
        raise ValueError(f"maze size must not exceed {config.MAX_MAZE_SIZE}, got ({rows}, {cols})")
    return rows, cols


def resolve_start(start_point, rows, cols):
    """Validate the requested start and snap it onto a cell position.

    Cells of a generated maze lie at even row/column indices, so the start is
    snapped down to the nearest even indices.

    Returns:
        (start, adjusted) where start is [row, col] and adjusted is True if snapped.

    Raises:
        ValueError: If the start lies outside the maze.
    """
    if start_point is None:
        start_point = config.DEFAULT_START_POINT
    point = to_point(start_point, "start_point")
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"start_point {point} is out of bounds for maze size ({rows}, {cols})")
    snapped = [r - r % 2, c - c % 2]
    return snapped, snapped != point


class MazeGenerator:
    """Generates perfect mazes and removes walls from existing mazes."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] start coordinate (default [0, 0]). Snapped to the
                nearest cell position if it lies on a passage/wall index.

        Returns:
            dict with keys:
                success (bool), error (str or None), algorithm (str),
                maze_matrix (numpy.ndarray uint8 of 0/1 or None),
                start_point ([row, col]), end_point ([row, col]),
                maze_size ([rows, cols]), start_adjusted (bool),
                generation_time (float seconds), connected (bool).
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "maze_size": None,
            "start_adjusted": False,
            "generation_time": 0.0,
            "connected": False,
        }
        try:
            name = normalize_algorithm(algorithm, config.GENERATION_ALGORITHMS)
            rows, cols = parse_size(size)
            start, adjusted = resolve_start(start_point, rows, cols)
            end = [2 * ((rows - 1) // 2), 2 * ((cols - 1) // 2)]
            began = time.perf_counter()
            maze = GENERATORS[name](rows, cols, start, self._rng)
            elapsed = time.perf_counter() - began
            maze = np.asarray(maze, dtype=np.uint8)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update({
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": start,
            "end_point": end,
            "maze_size": [rows, cols],
            "start_adjusted": adjusted,
            "generation_time": elapsed,
            "connected": is_connected(maze),
        })
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls.

        Args:
            maze_matrix: 2-D maze with 0 = path, 1 = wall.
            wall_count: Number of walls to remove (clamped to available interior walls).

        Returns:
            numpy.ndarray (uint8) with the walls removed.

        Raises:
            ValueError / TypeError for invalid input.
        """
        return self.remove_walls_detailed(maze_matrix, wall_count)["maze_matrix"]

    def remove_walls_detailed(self, maze_matrix, wall_count):
        """Remove walls and return a report including verification results.

        Returns:
            dict with keys maze_matrix, requested, removed, verified (bool: walls
            were removed as planned), connected (bool: connectivity after removal).
        """
        maze = coerce_maze(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        was_connected = is_connected(maze)
        candidates = np.argwhere(maze[1:-1, 1:-1] == 1) + 1
        requested = int(wall_count)
        count = min(requested, len(candidates))

        optimized = maze.copy()
        if count > 0:
            chosen = self._rng.choice(len(candidates), size=count, replace=False)
            picked = candidates[chosen]
            optimized[picked[:, 0], picked[:, 1]] = 0

        removed = int(np.count_nonzero(maze != optimized))
        still_connected = is_connected(optimized)
        if was_connected and not still_connected:
            raise RuntimeError("wall removal broke maze connectivity")

        self.last_removed_count = removed
        return {
            "maze_matrix": optimized.astype(np.uint8),
            "requested": requested,
            "removed": removed,
            "verified": removed == count,
            "connected": still_connected,
        }
