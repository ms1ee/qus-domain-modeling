"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
SUPPORTED_ALGORITHMS = tuple(SOLVERS)
_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}


def normalize_algorithm_name(algorithm: Any) -> str:
    """Return the canonical solver key ("dfs", "bfs" or "astar").

    Raises:
        TypeError: if algorithm is not a string.
        ValueError: if the algorithm is unsupported.
    """
    if not isinstance(algorithm, str):
        raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
    key = algorithm.strip().lower()
    key = _ALIASES.get(key, key)
    if key not in SOLVERS:
        raise ValueError(
            f"unsupported pathfinding algorithm '{algorithm}'; choose from {', '.join(SUPPORTED_ALGORITHMS)}"
        )
    return key


class PathFinder:
    """Solves mazes with a selected algorithm and returns uniform results."""

    def __init__(self):
        self.name = "PathFinder"
        self.last_result = None

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Find a path from start_point to end_point.

        Returns:
            dict with keys: algorithm, found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            error (None or message).
        """
        try:
            key = normalize_algorithm_name(algorithm)
            solver = SOLVERS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {
                "algorithm": algorithm if isinstance(algorithm, str) else None,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": str(exc),
            }

        outcome = result.to_dict()
        outcome["algorithm"] = key
        outcome["error"] = None
        self.last_result = outcome
        return outcome
