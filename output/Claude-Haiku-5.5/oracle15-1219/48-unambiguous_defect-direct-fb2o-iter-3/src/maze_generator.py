"""Maze generation facade and wall-removal post-processing."""

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PATH, WALL, normalize_algorithm_name
from maze_validator import MazeValidator, count_open_components


def _candidate_walls(maze):
    """Interior wall cells that have open cells on both sides along one axis."""
    walls = maze == WALL
    opened = ~walls
    candidates = np.zeros(maze.shape, dtype=bool)
    candidates[1:-1, :] |= walls[1:-1, :] & opened[:-2, :] & opened[2:, :]
    candidates[:, 1:-1] |= walls[:, 1:-1] & opened[:, :-2] & opened[:, 2:]
    candidates[0, :] = False
    candidates[-1, :] = False
    candidates[:, 0] = False
    candidates[:, -1] = False
    return [tuple(int(v) for v in pos) for pos in np.argwhere(candidates)]


class MazeGenerator:
    """Generates mazes with DFS or PRIM and performs wall removal."""

    GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}

    def __init__(self):
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=(0, 0), seed=None):
        """Generate a maze. Returns a dict with success, maze_matrix, start_point, end_point, generation_time, error."""
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            name = normalize_algorithm_name(algorithm)
            if name not in self.GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; "
                    f"expected one of {sorted(self.GENERATORS)}"
                )
            output = self.GENERATORS[name](size, start_point, seed)
            check = MazeValidator().validate(output["maze_matrix"], output["start_point"], output["end_point"])
            if not check["valid"]:
                raise RuntimeError(f"generated maze failed validation: {check['message']}")
            result.update(
                success=True,
                algorithm=name,
                maze_matrix=output["maze_matrix"],
                start_point=output["start_point"],
                end_point=output["end_point"],
                generation_time=output["generation_time"],
            )
        except Exception as exc:  # the generator must never crash the caller
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count interior walls and return the new matrix.

        Only walls that separate two open cells are removed, so connectivity is kept.
        The removal is verified by counting walls and open components afterwards.
        The number of walls actually removed is stored in self.last_removed_count.
        """
        check = MazeValidator().validate_format(maze_matrix)
        if not check["valid"]:
            raise ValueError(f"invalid maze matrix: {check['message']}")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        maze = np.asarray(maze_matrix).astype(np.uint8).copy()
        walls_before = int(np.count_nonzero(maze == WALL))
        components_before = count_open_components(maze)

        candidates = _candidate_walls(maze)
        rng = np.random.default_rng(seed)
        order = rng.permutation(len(candidates)) if candidates else []
        target = min(int(wall_count), len(candidates))

        removed = 0
        for idx in order:
            if removed >= target:
                break
            row, col = candidates[int(idx)]
            maze[row, col] = PATH
            removed += 1

        walls_after = int(np.count_nonzero(maze == WALL))
        if walls_after != walls_before - removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_open_components(maze) > components_before:
            raise RuntimeError("wall removal broke maze connectivity")

        self.last_removed_count = removed
        return maze
