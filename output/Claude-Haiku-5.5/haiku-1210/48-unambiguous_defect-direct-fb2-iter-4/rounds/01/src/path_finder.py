"""Unified pathfinding interface."""

from typing import Any, Dict

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import ALGORITHM_ALIASES
from maze_validator import MazeValidator

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


def normalize_solver_name(name: Any) -> str:
    """Map a user supplied algorithm name to 'dfs', 'bfs' or 'astar'."""
    if not isinstance(name, str):
        raise TypeError(f"algorithm must be a string, got {type(name).__name__}")
    key = name.strip().lower()
    if key not in ALGORITHM_ALIASES or ALGORITHM_ALIASES[key] not in SOLVERS:
        raise ValueError(
            f"unsupported pathfinding algorithm '{name}'; expected one of dfs, bfs, astar"
        )
    return ALGORITHM_ALIASES[key]


class PathFinder:
    """Validates inputs and dispatches to the selected pathfinding algorithm."""

    def __init__(self) -> None:
        self.validator = MazeValidator()
        self.last_error = None

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve the maze with the chosen algorithm.

        Returns a dict with found_solution, path, explored_nodes_count,
        search_time, path_length, algorithm and error (None on success).
        """
        try:
            name = normalize_solver_name(algorithm)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc), algorithm)

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._error_result(f"invalid input: {validation['message']}", name)

        try:
            outcome = SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc), name)

        outcome["algorithm"] = name
        outcome["error"] = None
        self.last_error = None
        return outcome

    def _error_result(self, message: str, algorithm: Any) -> Dict[str, Any]:
        self.last_error = message
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "search_time": 0.0,
            "path_length": 0,
            "algorithm": algorithm if isinstance(algorithm, str) else None,
            "error": message,
        }
