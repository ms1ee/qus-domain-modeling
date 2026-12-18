"""High-level maze generation facade with wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import count_components, normalize_size, open_mask
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) number of maze cells.
            start_point: optional [row, col] cell index to start from.
                DFS default [0, 0]; PRIM default [1, 1].
            seed: optional random seed.

        Returns:
            dict with keys maze_matrix (uint8 for DFS, int32 for PRIM),
            start_point and end_point (matrix coordinates [row, col]),
            generation_time (seconds), algorithm, size and error (None on success).
            On failure maze_matrix is None and error holds a message.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in GENERATORS:
            return self._error(
                f"Unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'",
                algorithm,
            )
        try:
            rows, cols = normalize_size(size)
        except ValueError as exc:
            return self._error(str(exc), name)
        try:
            outcome = GENERATORS[name](size=(rows, cols), start_point=start_point, seed=seed)
        except (ValueError, TypeError) as exc:
            return self._error(str(exc), name)
        return {
            "maze_matrix": outcome["maze_matrix"],
            "start_point": outcome["start_point"],
            "end_point": outcome["end_point"],
            "generation_time": outcome["generation_time"],
            "algorithm": name,
            "size": [rows, cols],
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open interior walls that separate two adjacent path cells.

        A wall cell (value 1) qualifies when its two opposite neighbours are
        both path cells (value 0). Exactly min(wall_count, candidates) walls are
        removed, so the count matches the request unless there are not enough
        candidates. Removing walls never disconnects the maze, and the number of
        connected components is verified after the change.

        Returns:
            A new numpy.ndarray with the same shape and dtype as the input.

        Raises:
            TypeError / ValueError for invalid matrices or wall counts.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise TypeError("maze_matrix must be a numpy.ndarray")
        if maze_matrix.ndim != 2 or maze_matrix.size == 0:
            raise ValueError("maze_matrix must be a non-empty 2-D array")
        if not np.issubdtype(maze_matrix.dtype, np.integer):
            raise TypeError(f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
        if np.any((maze_matrix != 0) & (maze_matrix != 1)):
            raise ValueError("maze_matrix may only contain the values 0 and 1")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")

        result = np.array(maze_matrix, copy=True)
        if wall_count == 0:
            return result

        height, width = result.shape
        if height < 3 or width < 3:
            return result

        inner = result[1:-1, 1:-1] == 1
        up = result[:-2, 1:-1] == 0
        down = result[2:, 1:-1] == 0
        left = result[1:-1, :-2] == 0
        right = result[1:-1, 2:] == 0
        mask = inner & ((up & down) | (left & right))
        candidates = [tuple(p) for p in (np.argwhere(mask) + 1).tolist()]

        rng = random.Random(seed)
        count = min(int(wall_count), len(candidates))
        for r, c in rng.sample(candidates, count):
            result[r, c] = 0

        before = count_components(open_mask(maze_matrix))
        after = count_components(open_mask(result))
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return result

    @staticmethod
    def _error(message, algorithm):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "size": None,
            "error": message,
        }
