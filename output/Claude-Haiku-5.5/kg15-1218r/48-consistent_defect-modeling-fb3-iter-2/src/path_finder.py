"""Unified pathfinding facade for DFS, BFS and A*."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.grid_utils import check_in_bounds, coerce_maze, parse_point

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


def _error_result(algorithm, message):
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "visit_order": [],
        "algorithm": algorithm,
        "error": message,
    }


class PathFinder:
    """Dispatch pathfinding requests to the algorithm implementations.

    Result dictionary keys:
        found_solution (bool), path (list of [row, col], ordered from end to
        start), explored_nodes_count (int), path_length (int, number of cells
        in path), search_time (float seconds), visit_order (list of [row, col]),
        algorithm (str), error (str or None).
    """

    def __init__(self, heuristic="manhattan"):
        self.heuristic = heuristic
        self.solvers = {
            "dfs": DFSSolver,
            "bfs": BFSSolver,
            "astar": lambda: AStarSolver(heuristic=self.heuristic),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D 0/1 maze (0 = path, 1 = wall).
            start_point, end_point: [row, col] path cells.

        Returns:
            dict with the keys described in the class docstring.
        """
        if not isinstance(algorithm, str):
            return _error_result(algorithm, "algorithm must be the string 'dfs', 'bfs' or 'astar'")
        name = algorithm.strip().lower()
        if name not in self.solvers:
            return _error_result(
                algorithm,
                f"unsupported algorithm '{algorithm}'; choose from {', '.join(SUPPORTED_ALGORITHMS)}",
            )
        try:
            maze = coerce_maze(maze_matrix)
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            check_in_bounds(start, maze.shape, "start_point")
            check_in_bounds(end, maze.shape, "end_point")
            if maze[start] != 0 or maze[end] != 0:
                raise ValueError("start and end points must be path cells (value 0)")
        except ValueError as exc:
            return _error_result(name, str(exc))

        solver = self.solvers[name]()
        result = solver.solve(maze, start, end)
        result["algorithm"] = name
        result["error"] = None
        return result
