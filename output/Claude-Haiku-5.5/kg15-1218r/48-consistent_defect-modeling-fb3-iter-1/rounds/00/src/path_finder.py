"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import failure_result, normalize_name
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Facade over the pathfinding algorithms.

    Result keys: found_solution, path (end -> start list of [row, col]),
    explored_nodes_count, path_length, search_time, algorithm, error.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar")."""
        name = normalize_name(algorithm)
        if name not in self.solvers:
            return failure_result(
                str(algorithm),
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"use one of {', '.join(self.SUPPORTED_ALGORITHMS)}",
            )
        result = self.solvers[name].solve(maze_matrix, start_point, end_point)
        result["algorithm"] = name
        return result
