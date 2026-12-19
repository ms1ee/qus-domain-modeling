"""Unified pathfinding interface delegating to DFS, BFS and A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import PATH_VALUE, ensure_maze, parse_point
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Solve mazes with a selected algorithm and return a uniform result dict.

    Result keys: success, algorithm, found_solution, path, explored_nodes_count,
    path_length, search_time, visited_order, error.
    `path` is a list of [row, col] coordinates ordered from end_point to
    start_point (PRD 2.5). `path_length` is the number of coordinates in `path`.
    `visited_order` lists every node visited, in visiting order, from start.
    """

    def __init__(self):
        self.search_records = []
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        try:
            key = self._normalize_algorithm(algorithm)
            maze = ensure_maze(maze_matrix)
            start = parse_point(start_point, maze.shape, "start_point")
            end = parse_point(end_point, maze.shape, "end_point")
            if maze[start[0], start[1]] != PATH_VALUE:
                raise ValueError(f"start_point [{start[0]}, {start[1]}] is a wall")
            if maze[end[0], end[1]] != PATH_VALUE:
                raise ValueError(f"end_point [{end[0]}, {end[1]}] is a wall")
            result = self._solvers[key].solve(maze, start, end)
        except (ValueError, TypeError) as exc:
            return self._error_result(str(exc))

        # PRD 2.5: path is the sequence from end to start.
        path = list(reversed(result.path))

        output = {
            "success": True,
            "algorithm": key,
            "found_solution": bool(result.found),
            "path": path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(len(path)),
            "search_time": float(result.search_time),
            "visited_order": result.visited_order,
            "error": None,
        }
        self.search_records.append(
            {
                "algorithm": key,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "found_solution": output["found_solution"],
                "explored_nodes_count": output["explored_nodes_count"],
                "path_length": output["path_length"],
                "search_time": output["search_time"],
            }
        )
        return output

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise ValueError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
        key = algorithm.strip().lower()
        if key not in SUPPORTED_SOLVERS:
            raise ValueError(
                f"unsupported pathfinding algorithm {algorithm!r}; choose from {SUPPORTED_SOLVERS}"
            )
        return key

    @staticmethod
    def _error_result(message):
        return {
            "success": False,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "error": message,
        }
