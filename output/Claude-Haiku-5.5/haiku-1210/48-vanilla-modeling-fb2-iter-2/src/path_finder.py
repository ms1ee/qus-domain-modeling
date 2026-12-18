"""Unified pathfinding entry point."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import failure_result
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the DFS, BFS or A* solver."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns a dict with found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm and error.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if key not in self.SOLVERS:
            return failure_result(
                str(algorithm),
                f"unsupported solver {algorithm!r}; choose from {sorted(self.SOLVERS)}",
            )
        try:
            solver = self.SOLVERS[key]()
            return solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return failure_result(key, f"pathfinding failed: {exc}")
