"""Maze generation (DFS and Prim), wall removal, and the generator facade."""

import random
import time
from collections import deque

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import (
    DIRECTIONS,
    check_in_bounds,
    count_open_components,
    has_open_neighbor,
    normalize_point,
    normalize_size,
)
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator


def _connect_point(maze, point):
    """Open point and carve the shortest wall passage to the nearest open cell.

    Keeps the maze connected when the requested point lies on a wall position.
    """
    if maze[point] == 0:
        return maze
    rows, cols = maze.shape
    parents = {point: None}
    queue = deque([point])
    target = None
    while queue:
        cur = queue.popleft()
        if cur != point and maze[cur] == 0:
            target = cur
            break
        for d_row, d_col in DIRECTIONS:
            nxt = (cur[0] + d_row, cur[1] + d_col)
            if 0 <= nxt[0] < rows and 0 <= nxt[1] < cols and nxt not in parents:
                parents[nxt] = cur
                queue.append(nxt)
    if target is None:
        maze[point] = 0
        return maze
    node = target
    while node is not None:
        maze[node] = 0
        node = parents[node]
    return maze


class WallRemover:
    """Post-processes a maze by opening random walls.

    Only walls adjacent to an open cell are opened, so the number of open
    regions never grows. The result is verified after removal; if connectivity
    were broken the original maze is returned unchanged.

    Attributes:
        wall_count: number of walls requested for removal.
        removed_count: number of walls actually removed in the last call.
        last_error: message describing a failed verification, or None.
    """

    def __init__(self, wall_count=0):
        self.wall_count = wall_count
        self.removed_count = 0
        self.last_error = None

    def remove(self, maze_matrix, wall_count, seed=None):
        """Return a copy of maze_matrix with up to wall_count walls removed."""
        errors = MazeValidator().validate_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        self.wall_count = int(wall_count)
        self.last_error = None
        rng = random.Random(seed)
        original = maze_matrix.astype(np.uint8, copy=True)
        result = original.copy()
        regions_before = count_open_components(original)
        walls_before = int(np.count_nonzero(original == 1))

        wall_cells = [tuple(cell) for cell in np.argwhere(result == 1).tolist()]
        rng.shuffle(wall_cells)
        removed = 0
        for cell in wall_cells:
            if removed >= self.wall_count:
                break
            if not has_open_neighbor(result, cell):
                continue
            result[cell] = 0
            removed += 1

        walls_after = int(np.count_nonzero(result == 1))
        regions_after = count_open_components(result)
        if regions_after > regions_before or walls_after != walls_before - removed:
            self.last_error = "connectivity verification failed; original maze kept"
            self.removed_count = 0
            return original

        self.removed_count = removed
        return result


class MazeGenerator:
    """Facade for maze generation with DFS or Prim's algorithm.

    Attributes:
        last_generation_time: seconds taken by the last generate call.
        last_generator: the algorithm object used by the last generate call.
        last_error: error message from the last remove_walls call, or None.
    """

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self):
        self.last_generation_time = 0.0
        self.last_generator = None
        self.last_error = None
        self._wall_remover = WallRemover()

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or [rows, cols].
            start_point: [row, col] start (default [0, 0]). The returned
                start_point equals the requested start. If it lies on a wall
                position, a passage is carved from it to the maze so the
                maze stays connected.
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
            end_point, generation_time, algorithm, size and error (None on
            success). On invalid input maze_matrix, start_point and end_point
            are None and error holds the message.
        """

        def failure(message):
            return {
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": algorithm,
                "size": None,
                "error": message,
            }

        if not isinstance(algorithm, str) or algorithm.lower() not in self.ALGORITHMS:
            return failure(
                f"unsupported algorithm {algorithm!r}; choose from dfs, prim"
            )
        name = algorithm.lower()
        if seed is not None and not isinstance(seed, (int, str)):
            return failure("seed must be an int, a str, or None")

        try:
            rows, cols = normalize_size(size)
            start = normalize_point(
                [0, 0] if start_point is None else start_point, "start_point"
            )
            check_in_bounds(start, (rows, cols), "start_point")
        except (TypeError, ValueError) as exc:
            return failure(str(exc))

        cell_start = (start[0] - start[0] % 2, start[1] - start[1] % 2)
        end_cell = ((rows - 1) // 2 * 2, (cols - 1) // 2 * 2)
        rng = random.Random(seed)
        generator = self.ALGORITHMS[name]()

        began = time.perf_counter()
        maze = generator.generate((rows, cols), cell_start, rng)
        if start != cell_start:
            maze = _connect_point(maze, start)
        elapsed = time.perf_counter() - began

        self.last_generation_time = elapsed
        self.last_generator = generator
        return {
            "maze_matrix": maze,
            "start_point": [start[0], start[1]],
            "end_point": [end_cell[0], end_cell[1]],
            "generation_time": elapsed,
            "algorithm": name,
            "size": [rows, cols],
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove walls while keeping the maze connected.

        Never raises for invalid input. On invalid input the error is stored
        in last_error and a safe array is returned: a copy of the input when it
        is a numpy.ndarray, otherwise an empty uint8 array.

        Returns:
            numpy.ndarray (uint8) with walls removed.
        """
        self.last_error = None
        try:
            return self._wall_remover.remove(maze_matrix, wall_count, seed=seed)
        except (ValueError, TypeError) as exc:
            self.last_error = str(exc)
            if isinstance(maze_matrix, np.ndarray):
                return maze_matrix.copy()
            return np.empty((0, 0), dtype=np.uint8)
