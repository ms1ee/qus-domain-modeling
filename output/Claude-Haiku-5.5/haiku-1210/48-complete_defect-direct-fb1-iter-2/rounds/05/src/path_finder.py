"""Unified pathfinding facade dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms._common import failure_result
from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm_name(algorithm: Any) -> str:
    """Map a solver name (e.g. "DFS", "A*", "a_star") to its canonical name.

    Raises:
        TypeError: if the name is not a string.
        ValueError: if the name is not supported.
    """
    if not isinstance(algorithm, str):
        raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
    key = algorithm.strip().lower()
    if key not in ALGORITHM_ALIASES:
        raise ValueError(f"Unsupported algorithm '{algorithm}'. Supported: dfs, bfs, astar (A*)")
    return ALGORITHM_ALIASES[key]


class PathFinder:
    """Entry point for solving mazes with a named algorithm."""

    def __init__(self) -> None:
        self._solvers = {
            "dfs": solve_dfs,
            "bfs": solve_bfs,
            "astar": solve_astar,
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (aliases "A*", "a_star" accepted; case-insensitive).
            maze_matrix: numpy.ndarray with 0 = open and 1 = wall.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        try:
            name = normalize_algorithm_name(algorithm)
        except (TypeError, ValueError) as exc:
            return failure_result(str(algorithm), str(exc))

        report = MazeValidator().validate(
            maze_matrix, start_point, end_point, require_connected=False
        )
        if not report["valid"]:
            return failure_result(name, report["message"])

        return self._solvers[name](maze_matrix, start_point, end_point)
