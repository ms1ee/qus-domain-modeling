"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_result
from algorithms.dfs_solver import solve_dfs


class PathFinder:
    """Dispatch pathfinding requests to a named algorithm."""

    SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def __init__(self):
        self.last_error = None

    def available_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(self.SOLVERS.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the requested algorithm ("dfs", "bfs" or "astar").

        Returns a dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time, error and algorithm.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.SOLVERS:
            message = (
                f"unsupported algorithm {algorithm!r}; "
                f"choose from {', '.join(self.SOLVERS)}"
            )
            self.last_error = message
            result = make_result(error=message)
            result["algorithm"] = str(algorithm)
            return result

        try:
            result = self.SOLVERS[key](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            result = make_result(error=f"unexpected error in {key}: {exc}")
        result["algorithm"] = key
        self.last_error = result["error"]
        return result
