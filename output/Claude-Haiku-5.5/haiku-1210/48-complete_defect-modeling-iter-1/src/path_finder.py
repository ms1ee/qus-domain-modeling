"""Pathfinding facade that dispatches to DFS, BFS or A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from maze_validator import MazeValidator, normalize_matrix, parse_coordinate


class PathFinder:
    """Solves mazes with a selected algorithm and returns a uniform result dict."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self, heuristic="manhattan"):
        self.validator = MazeValidator()
        self.heuristic = heuristic

    def _build_solver(self, name):
        if name == "astar":
            return AStarSolver(heuristic=self.heuristic)
        return self.SOLVERS[name]()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Returns:
            dict with keys: success, algorithm, found_solution, path,
            explored_nodes_count, path_length, search_time, message, error.
            path is a list of [row, column] coordinates (empty when not found).
        """
        response = {
            "success": False,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "message": "",
            "error": None,
        }

        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.SOLVERS:
            response["error"] = f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
            return response
        response["algorithm"] = name

        validation = self.validator.validate(maze_matrix, start_point, end_point, check_connectivity=False)
        if not validation["valid"]:
            response["error"] = validation["message"]
            return response

        arr, _ = normalize_matrix(maze_matrix)
        start = parse_coordinate(start_point, "start_point")
        end = parse_coordinate(end_point, "end_point")

        try:
            result = self._build_solver(name).solve(arr, start, end)
        except (ValueError, TypeError, MemoryError) as exc:
            response["error"] = f"search failed: {exc}"
            return response

        response.update(
            success=True,
            found_solution=result.found,
            path=result.path,
            explored_nodes_count=result.nodes_explored,
            path_length=result.path_length,
            search_time=result.search_time,
            message="path found" if result.found else "no path exists between start_point and end_point",
        )
        return response
