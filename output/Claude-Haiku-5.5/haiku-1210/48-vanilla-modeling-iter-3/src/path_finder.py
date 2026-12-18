"""Unified pathfinding interface that delegates to the solver implementations."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to DFS, BFS or A* solvers."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.algorithm_name = None
        self._solvers = {name: cls() for name, cls in self.SOLVERS.items()}

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze with the named algorithm ('dfs', 'bfs', 'astar').

        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, error.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else ""
        if name not in self._solvers:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": algorithm,
                "error": f"unsupported pathfinding algorithm {algorithm!r}; use 'dfs', 'bfs' or 'astar'",
            }
        self.algorithm_name = name
        output = self._solvers[name].solve(maze_matrix, start_point, end_point).to_dict()
        output["algorithm"] = name
        return output
