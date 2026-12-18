"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm_name(name: Any) -> str:
    """Return canonical algorithm key ('dfs', 'bfs' or 'astar').

    Raises:
        TypeError: If name is not a string.
        ValueError: If the algorithm is unsupported.
    """
    if not isinstance(name, str):
        raise TypeError("algorithm name must be a string")
    key = name.strip().lower()
    if key not in _ALIASES:
        raise ValueError(f"unsupported algorithm '{name}'; choose from: dfs, bfs, astar")
    return _ALIASES[key]


def _failure(message: str) -> Dict[str, Any]:
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "algorithm": None,
        "error": message,
    }


class PathFinder:
    """Dispatches pathfinding requests to the appropriate solver."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.solvers = {key: cls() for key, cls in self.SOLVERS.items()}

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with the selected algorithm.

        Returns:
            Dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm and error (None on success). Invalid input
            yields found_solution False with an explanatory error message.
        """
        try:
            key = normalize_algorithm_name(algorithm)
            result = self.solvers[key].solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # never crash the caller on bad input
            message = str(exc) or type(exc).__name__
            return _failure(message)
        result["algorithm"] = key
        result["error"] = None
        return result
