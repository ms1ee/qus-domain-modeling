"""Maze generation facade and post-processing (wall removal).

Generated mazes have shape (2*size+1, 2*size+1). `size` is the number of
logical cells per side. The returned start and end points are [row, column]
coordinates in matrix space (open cells). The input start_point is a cell
coordinate in the range [0, size-1]; its default is [0, 0].
"""

import time

import numpy as np

from algorithms.common import bfs_distances, check_matrix, count_open_components
from algorithms.common import open_neighbors, parse_coordinate
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config

SUPPORTED_ALGORITHMS = ("dfs", "prim")


def _generation_error(message, algorithm=None):
    return {
        "success": False,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "error_message": message,
    }


def _wall_error(message):
    return {
        "success": False,
        "maze_matrix": None,
        "requested": None,
        "removed_count": 0,
        "walls_before": 0,
        "walls_after": 0,
        "connectivity_preserved": False,
        "error_message": message,
    }


def find_farthest_point(maze, start):
    """Return the [row, col] of the open cell farthest from start."""
    distances = bfs_distances(maze, start)
    farthest = max(distances, key=distances.get)
    return [int(farthest[0]), int(farthest[1])]


class MazeGenerator:
    """Creates mazes with DFS or Prim and removes walls for post-processing."""

    def __init__(self, config=None):
        if config is None:
            config = Config()
        elif isinstance(config, dict):
            config = Config(config)
        elif not isinstance(config, Config):
            raise TypeError("config must be a Config, a dict or None")
        self.config = config
        self.algorithm_name = None

    def generate(self, algorithm, size=None, start_point=None, seed=None):
        """Generate a maze.

        Returns a dict with keys: success, algorithm, maze_matrix,
        start_point, end_point, generation_time, error_message.
        """
        if not isinstance(algorithm, str):
            return _generation_error("algorithm must be a string: 'dfs' or 'prim'")
        algo = algorithm.strip().lower()
        if algo not in SUPPORTED_ALGORITHMS:
            return _generation_error(
                f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}", algo)

        if size is None:
            size = self.config.get("maze", "default_size", 10)
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            return _generation_error("size must be an integer", algo)
        size = int(size)
        if size <= 0:
            return _generation_error(f"size must be positive, got {size}", algo)

        if start_point is None:
            start_point = self.config.get("maze", "default_start_point", [0, 0])
        start_cell, error = parse_coordinate(start_point, (size, size), "start_point")
        if error is not None:
            return _generation_error(error, algo)

        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, (int, np.integer))):
            return _generation_error("seed must be an integer or None", algo)

        try:
            began = time.perf_counter()
            if algo == "dfs":
                generator = DFSGenerator(size, start_cell, seed=seed)
            else:
                generator = PrimGenerator(size, start_cell, seed=seed)
            maze = np.asarray(generator.generate(), dtype=np.uint8)
            elapsed = time.perf_counter() - began
        except Exception as exc:
            return _generation_error(f"maze generation failed: {exc}", algo)

        start_matrix = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
        end_matrix = find_farthest_point(maze, tuple(start_matrix))
        self.algorithm_name = algo
        return {
            "success": True,
            "algorithm": algo,
            "maze_matrix": maze,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": float(elapsed),
            "size": size,
            "error_message": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove up to wall_count interior walls and return the new matrix.

        Raises ValueError with a descriptive message on invalid input.
        """
        result = self.remove_walls_detailed(maze_matrix, wall_count, seed)
        if not result["success"]:
            raise ValueError(result["error_message"])
        return result["maze_matrix"]

    def remove_walls_detailed(self, maze_matrix, wall_count, seed=None):
        """Remove walls and return a detailed report with verification data.

        Only interior walls with at least two open neighbours are removed, so
        each removal creates an extra route. Connectivity is verified after
        every removal and removals that would split the maze are reverted.
        """
        maze, error = check_matrix(maze_matrix)
        if error is not None:
            return _wall_error(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            return _wall_error("wall_count must be an integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            return _wall_error(f"wall_count must be non-negative, got {wall_count}")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, (int, np.integer))):
            return _wall_error("seed must be an integer or None")

        try:
            rng = np.random.default_rng(seed)
            height, width = maze.shape
            walls_before = int(np.count_nonzero(maze))
            components_before = count_open_components(maze)

            candidates = []
            for row in range(1, height - 1):
                for col in range(1, width - 1):
                    if maze[row, col] == 1 and sum(
                            1 for _ in open_neighbors(maze, (row, col))) >= 2:
                        candidates.append((row, col))

            order = rng.permutation(len(candidates)) if candidates else []
            removed = 0
            for index in order:
                if removed >= wall_count:
                    break
                row, col = candidates[int(index)]
                if maze[row, col] == 0:
                    continue
                maze[row, col] = 0
                if count_open_components(maze) <= components_before:
                    removed += 1
                else:
                    maze[row, col] = 1

            walls_after = int(np.count_nonzero(maze))
            connectivity_ok = count_open_components(maze) <= components_before
            if walls_before - walls_after != removed or not connectivity_ok:
                return _wall_error("wall removal verification failed")
        except Exception as exc:
            return _wall_error(f"wall removal failed: {exc}")

        warning = None
        if removed < wall_count:
            warning = (f"only {removed} of {wall_count} requested walls could be removed "
                       "without breaking connectivity")
        return {
            "success": True,
            "maze_matrix": maze,
            "requested": wall_count,
            "removed_count": removed,
            "walls_before": walls_before,
            "walls_after": walls_after,
            "connectivity_preserved": connectivity_ok,
            "warning": warning,
            "error_message": None,
        }
