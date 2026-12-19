"""Path-finding facade that delegates to the DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import build_result
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches path-finding requests to the requested algorithm.

    Coordinates are [row, column]. ``solve`` returns a dict with keys
    found_solution, path, explored_nodes_count, path_length, search_time,
    algorithm and error.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, astar_heuristic: str = "manhattan") -> None:
        self.start_point: Any = None
        self.end_point: Any = None
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(heuristic=astar_heuristic),
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar")."""
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self._solvers:
            return build_result(
                str(algorithm), [], 0, 0.0,
                f"unsupported search algorithm {algorithm!r}; "
                f"supported: {', '.join(self.SUPPORTED_ALGORITHMS)}",
            )
        self.start_point = start_point
        self.end_point = end_point
        try:
            return self._solvers[name].solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return build_result(name, [], 0, 0.0, f"unexpected error during search: {exc}")
