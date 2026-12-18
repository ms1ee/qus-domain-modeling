"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import validate_search_inputs
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches a search to the requested algorithm.

    Attributes:
        start_point: last validated start coordinate [row, col].
        end_point: last validated end coordinate [row, col].
        algorithm: last algorithm name used.
        heuristic: heuristic name used by A*.
    """

    ALGORITHMS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self, heuristic="manhattan"):
        AStarSolver(heuristic)  # validates the heuristic name early
        self.heuristic = heuristic
        self.start_point = None
        self.end_point = None
        self.algorithm = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns dict with success, error, algorithm, found_solution, path,
        explored_nodes_count, path_length, search_time, start_point, end_point.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.ALGORITHMS:
            return self._error(
                f"unsupported search algorithm {algorithm!r}; choose from dfs, bfs, astar"
            )
        try:
            maze, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(str(exc))

        if name == "astar":
            solver = AStarSolver(self.heuristic)
        else:
            solver = self.ALGORITHMS[name]()
        output = solver.solve(maze, start, end)

        self.algorithm = name
        self.start_point = start
        self.end_point = end
        error = None
        if not output["found_solution"]:
            error = "no path exists between start_point and end_point"
        return {
            "success": True,
            "error": error,
            "algorithm": name,
            "found_solution": output["found_solution"],
            "path": output["path"],
            "explored_nodes_count": output["nodes_explored"],
            "path_length": output["path_length"],
            "search_time": output["search_time"],
            "start_point": start,
            "end_point": end,
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "start_point": None,
            "end_point": None,
        }
