"""Unified pathfinding interface dispatching to the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from utils.grid import make_search_result

SOLVER_REGISTRY = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}


class PathFinder:
    """Facade that runs a named pathfinding algorithm on a maze."""

    def __init__(self):
        self.start_point = None
        self.end_point = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D array with 0 (path) and 1 (wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int, number of nodes on
            the path), search_time (float seconds), error (str or None) and
            algorithm (str).
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in SOLVER_REGISTRY:
            return make_search_result(
                False, [], 0, 0.0,
                error=f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        self.start_point = start_point
        self.end_point = end_point
        try:
            result = SOLVER_REGISTRY[name]().solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # keep the program alive on unexpected failures
            result = make_search_result(False, [], 0, 0.0,
                                        error=f"unexpected error in {name} search: {exc}")
        result["algorithm"] = name
        return result
