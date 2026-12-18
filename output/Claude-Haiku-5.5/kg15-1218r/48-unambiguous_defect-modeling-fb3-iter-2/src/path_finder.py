"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import make_error_result
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Dispatches path searches to the selected algorithm."""

    def __init__(self, heuristic="manhattan"):
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(heuristic),
        }
        self.algorithm_name = None
        self.visited_matrix = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Returns a dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, visited_matrix, success,
        error_message. Paths are lists of [row, column] coordinates.
        """
        if not isinstance(algorithm, str):
            return make_error_result(str(algorithm),
                                     "algorithm must be a string: 'dfs', 'bfs' or 'astar'")
        name = algorithm.strip().lower()
        solver = self.solvers.get(name)
        if solver is None:
            return make_error_result(
                name, f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}")
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:
            return make_error_result(name, f"search failed: {exc}")
        self.algorithm_name = name
        self.visited_matrix = result.get("visited_matrix")
        return result
