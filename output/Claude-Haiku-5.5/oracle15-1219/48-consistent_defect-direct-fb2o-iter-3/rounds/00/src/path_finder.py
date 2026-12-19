"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

_ALIASES = {"a*": "astar"}


class PathFinder:
    """Dispatch pathfinding requests to the appropriate solver."""

    def __init__(self):
        self._solvers = {"dfs": DFSSolver(), "bfs": BFSSolver(), "astar": AStarSolver()}

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Solve the maze.

        Returns a dict with keys: found_solution, path (start to end),
        explored_nodes_count, path_length, search_time, algorithm, error.
        Invalid input yields found_solution False and a descriptive error.
        """
        result: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str):
                raise ValueError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
            name = algorithm.lower().strip()
            name = _ALIASES.get(name, name)
            if name not in self._solvers:
                raise ValueError(f"unsupported pathfinding algorithm {algorithm!r}")
            solver_result = self._solvers[name].solve(maze_matrix, start_point, end_point)
            result.update(solver_result)
            result["algorithm"] = name
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
