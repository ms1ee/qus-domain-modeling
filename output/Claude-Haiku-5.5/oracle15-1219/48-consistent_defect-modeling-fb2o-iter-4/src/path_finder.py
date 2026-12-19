"""Unified pathfinding facade over the DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Dict, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatch pathfinding requests to the requested algorithm.

    ``solve`` returns a dictionary with the keys ``found_solution``, ``path``,
    ``explored_nodes_count``, ``path_length``, ``search_time`` and ``error``.
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
    ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar",
               "a_star": "astar", "a-star": "astar"}

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None

    @classmethod
    def normalize(cls, algorithm: Any) -> Optional[str]:
        """Map a user-supplied algorithm name to a canonical key, or None."""
        if not isinstance(algorithm, str):
            return None
        return cls.ALIASES.get(algorithm.strip().lower())

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Run the selected algorithm and return a result dictionary."""
        key = self.normalize(algorithm)
        if key is None:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "search_time": 0.0,
                "path_length": 0,
                "algorithm": str(algorithm),
                "error": f"Unsupported algorithm '{algorithm}'. Choose from: dfs, bfs, astar.",
            }
        self.algorithm_name = key
        try:
            result = self.SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never let a solver crash the caller
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "search_time": 0.0,
                "path_length": 0,
                "algorithm": key,
                "error": f"Unexpected error in {key} solver: {exc}",
            }
        output = result.to_dict()
        output["algorithm"] = key
        return output
