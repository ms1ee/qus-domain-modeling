"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

import time

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from utils.grid_utils import check_endpoints, parse_coordinate, to_list

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}
_ALIASES = {"a*": "astar", "a_star": "astar"}


def normalize_solver_name(algorithm):
    """Normalize an algorithm name to 'dfs', 'bfs' or 'astar'."""
    if not isinstance(algorithm, str):
        raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
    name = algorithm.strip().lower()
    name = _ALIASES.get(name, name)
    if name not in SOLVERS:
        raise ValueError(f"unsupported algorithm '{algorithm}'; choose from dfs, bfs, astar")
    return name


def _validate_maze(maze_matrix):
    if maze_matrix is None:
        raise TypeError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix could not be converted to an array: {exc}") from exc
    if not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)):
        raise TypeError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-D, got {arr.ndim}-D")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix may contain only 0 (path) and 1 (wall)")
    return arr.astype(np.int64)


class PathFinder:
    """Run a named pathfinding algorithm on a maze matrix."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve for a path.

        Returns a dict with keys: algorithm, found_solution, path (end -> start
        list of [row, col]), explored_nodes_count, path_length, search_time
        (seconds), message, error (None on success).
        """
        result = {
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "message": "",
            "error": None,
        }
        try:
            name = normalize_solver_name(algorithm)
            result["algorithm"] = name
            maze = _validate_maze(maze_matrix)
            start = parse_coordinate(start_point, "start_point")
            end = parse_coordinate(end_point, "end_point")
            check_endpoints(maze, start, end)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            result["message"] = f"Pathfinding aborted: {exc}"
            return result

        began = time.perf_counter()
        solution = SOLVERS[name](maze, start, end)
        elapsed = time.perf_counter() - began

        found = bool(solution["found_solution"])
        result.update(
            found_solution=found,
            path=[to_list(p) for p in solution["path"]],
            explored_nodes_count=int(solution["explored_nodes_count"]),
            path_length=int(solution["path_length"]),
            search_time=elapsed,
            message="Path found." if found else "No path found between start and end.",
        )
        return result
