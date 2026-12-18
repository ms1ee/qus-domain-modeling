"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.base import (
    OPEN,
    WALL,
    bfs_distances,
    count_components,
    normalize_point,
    normalize_size,
    snap_to_cell,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator


def _farthest_cell(maze, start):
    """Return the open cell with the greatest BFS distance from start."""
    best, best_distance = start, -1
    for node, distance in bfs_distances(maze, start).items():
        if distance > best_distance:
            best, best_distance = node, distance
    return best


def _is_removable(maze, r, c) -> bool:
    """A wall is removable when it separates two open cells in a straight line."""
    if maze[r, c] != WALL:
        return False
    vertical = maze[r - 1, c] == OPEN and maze[r + 1, c] == OPEN
    horizontal = maze[r, c - 1] == OPEN and maze[r, c + 1] == OPEN
    return bool(vertical or horizontal)


def remove_walls(maze_matrix, wall_count, seed=None) -> np.ndarray:
    """Randomly open up to ``wall_count`` interior walls.

    Border walls are never removed. After each removal the number of connected
    components is verified; a removal that would disconnect the maze is reverted.
    Returns a new uint8 matrix. Raises ValueError/TypeError on invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
        raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
    if wall_count < 0:
        raise ValueError(f"wall_count must be non-negative, got {wall_count}")
    validation = MazeValidator(check_connectivity=False).validate(maze_matrix)
    if not validation["valid"]:
        raise ValueError("invalid maze matrix: " + "; ".join(validation["error_messages"]))

    maze = np.array(maze_matrix, dtype=np.uint8)
    rows, cols = maze.shape
    components_before = count_components(maze)

    candidates = [(r, c) for r in range(1, rows - 1) for c in range(1, cols - 1)
                  if _is_removable(maze, r, c)]
    random.Random(seed).shuffle(candidates)

    removed = 0
    for r, c in candidates:
        if removed >= wall_count:
            break
        if not _is_removable(maze, r, c):
            continue
        maze[r, c] = OPEN
        if count_components(maze) > components_before:
            maze[r, c] = WALL  # revert: removal broke connectivity
            continue
        removed += 1
    return maze


class MazeGenerator:
    """Generates mazes with the DFS or PRIM algorithm.

    generate(...) returns a dict with keys:
        success (bool), maze_matrix (ndarray uint8 or None), start_point ([r, c] or None),
        end_point ([r, c] or None), generation_time (float seconds), algorithm (str),
        shape (tuple or None), error (str or None)
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")
    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None):
        self.config = config
        self.last_result = None
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None) -> dict:
        result = {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "shape": None,
            "error": None,
        }
        try:
            key = algorithm.lower() if isinstance(algorithm, str) else None
            if key not in self.GENERATORS:
                raise ValueError(f"unsupported algorithm {algorithm!r}; choose from {list(self.SUPPORTED_ALGORITHMS)}")
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = [0, 0]
            start = normalize_point(start_point, (rows, cols))
            if seed is None and self.config is not None:
                seed = self.config.get("random_seed")

            generator = self.GENERATORS[key](rng=random.Random(seed))
            began = time.perf_counter()
            maze = generator.generate((rows, cols), start)
            elapsed = time.perf_counter() - began

            snapped = snap_to_cell((rows, cols), start)
            end = _farthest_cell(maze, snapped)
            result.update({
                "success": True,
                "maze_matrix": maze,
                "start_point": [snapped[0], snapped[1]],
                "end_point": [end[0], end[1]],
                "generation_time": elapsed,
                "algorithm": key,
                "shape": (rows, cols),
            })
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        self.last_result = result
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Wall-removal post-processing; records how many walls were actually removed."""
        updated = remove_walls(maze_matrix, wall_count, seed=seed)
        before = int(np.count_nonzero(np.asarray(maze_matrix) == WALL))
        after = int(np.count_nonzero(updated == WALL))
        self.last_removed_count = before - after
        return updated
