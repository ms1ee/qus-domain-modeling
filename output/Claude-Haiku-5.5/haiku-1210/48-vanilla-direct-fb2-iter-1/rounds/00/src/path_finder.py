"""Unified pathfinding interface over DFS, BFS and A* solvers."""
from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import build_error_result
from algorithms.dfs_solver import solve_dfs


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    def __init__(self):
        self._solvers = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def available_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(self._solvers.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray maze (0 path, 1 wall).
            start_point, end_point: [row, col] coordinates.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm and error (None or message).
        """
        name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        solver = self._solvers.get(name)
        if solver is None:
            return build_error_result(
                name,
                f"unsupported pathfinding algorithm '{algorithm}'; "
                f"supported: {', '.join(self._solvers)}",
            )
        try:
            return solver(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return build_error_result(name, f"unexpected pathfinding error: {exc}")
