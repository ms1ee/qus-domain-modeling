"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import search_failure
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solve mazes with a selected algorithm.

    Result keys: success, error, found_solution, path, explored_nodes_count,
    path_length, search_time, algorithm, solution_path.
    Coordinates use [row, column] format. ``path`` runs from start to end.
    For DFS it is the full visiting trail (including backtracking), and
    ``solution_path`` holds the simple start-to-end path.
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.start_point = None
        self.end_point = None
        self.visited_matrix = None
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start to end with the chosen algorithm."""
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.SOLVERS:
            return search_failure(
                str(algorithm),
                f"unsupported algorithm '{algorithm}'; choose 'dfs', 'bfs' or 'astar'",
            )
        solver = self.SOLVERS[name]()
        result = solver.solve(maze_matrix, start_point, end_point)
        self.visited_matrix = solver.visited_matrix
        if result["success"]:
            self.start_point = list(result and start_point)
            self.end_point = list(end_point)
        self.last_result = result
        return result
