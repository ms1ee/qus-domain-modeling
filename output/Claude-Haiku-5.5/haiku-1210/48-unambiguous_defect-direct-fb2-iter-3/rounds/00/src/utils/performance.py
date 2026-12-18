"""Performance comparison and maze complexity evaluation."""

from typing import Any, Dict, List

import numpy as np

from algorithms.grid_utils import bfs_distances, open_neighbors
from algorithms.search_common import prepare_search
from config import DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, PATH
from maze_validator import MazeValidator
from path_finder import PathFinder


def is_valid_path(maze: np.ndarray, path, start, end) -> bool:
    """Check that a path starts/ends correctly, uses open cells and only adjacent steps."""
    if not path or list(path[0]) != list(start) or list(path[-1]) != list(end):
        return False
    for idx, node in enumerate(path):
        if int(maze[node[0], node[1]]) != PATH:
            return False
        if idx > 0:
            prev = path[idx - 1]
            if abs(node[0] - prev[0]) + abs(node[1] - prev[1]) != 1:
                return False
    return True


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    SUPPORTED = ("dfs", "bfs", "astar")

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=("dfs", "bfs", "astar"),
                           iterations=DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run several algorithms on the same maze and build a report.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.
            algorithms: Names among "dfs", "bfs", "astar".
            iterations: Number of timed runs per algorithm (>= 1).

        Returns:
            Dict with success, results (per algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison
            and recommendations (list of str). On invalid input,
            success is False and an error message is included.
        """
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            algo_list = self._normalize_algorithms(algorithms)
        except ValueError as exc:
            return self._failure(str(exc))
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure("iterations must be a positive integer")
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(str(exc))

        results: Dict[str, Dict[str, Any]] = {}
        for algo in algo_list:
            times: List[float] = []
            explored_counts: List[int] = []
            last = None
            for _ in range(int(iterations)):
                res = self._finder.solve(algo, maze, list(start), list(end))
                if res.get("error"):
                    return self._failure(f"{algo}: {res['error']}")
                times.append(res["search_time"])
                explored_counts.append(res["explored_nodes_count"])
                last = res
            found = bool(last["found_solution"])
            results[algo] = {
                "found_solution": found,
                "avg_time": sum(times) / len(times),
                "min_time": min(times),
                "max_time": max(times),
                "avg_explored_nodes": sum(explored_counts) / len(explored_counts),
                "explored_nodes": int(last["explored_nodes_count"]),
                "path_length": int(last["path_length"]),
                "path_valid": is_valid_path(maze, last["path"], start, end) if found else False,
            }

        return {
            "success": True,
            "error": None,
            "maze_shape": list(maze.shape),
            "start_point": list(start),
            "end_point": list(end),
            "iterations": int(iterations),
            "results": results,
            "time_comparison": {a: results[a]["avg_time"] for a in algo_list},
            "explored_comparison": {a: results[a]["explored_nodes"] for a in algo_list},
            "path_length_comparison": {a: results[a]["path_length"] for a in algo_list},
            "recommendations": self._recommend(results),
        }

    def evaluate_complexity(self, maze_matrix) -> Dict[str, Any]:
        """Compute structural statistics and a complexity score.

        Score formula:
            path_length + 0.5 * dead_ends + 1.0 * branch_points + 0.1 * open_cells
        where path_length is the BFS distance from the first open cell to the
        farthest reachable open cell, dead ends are open cells with one open
        neighbour and branch points are open cells with three or more.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).

        Returns:
            Dict with success, complexity_score, difficulty, statistics
            (path_length, branch_points, dead_ends, open_cells, ...),
            start_point and end_point.
        """
        maze, errors = MazeValidator.check_matrix(maze_matrix)
        if errors:
            return {"success": False, "error": "; ".join(errors)}
        grid = maze.tolist()
        height, width = maze.shape
        open_cells = [(r, c) for r in range(height) for c in range(width) if grid[r][c] == PATH]
        if not open_cells:
            return {"success": False, "error": "maze contains no open (path) cells"}

        start = open_cells[0]
        dist = bfs_distances(grid, start)
        far_index = np.unravel_index(int(np.argmax(dist)), dist.shape)
        end = [int(far_index[0]), int(far_index[1])]
        path_length = int(dist[end[0], end[1]])
        reachable = int(np.count_nonzero(dist >= 0))

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = len(open_neighbors(grid, row, col))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = len(open_cells)
        score = round(path_length + 0.5 * dead_ends + 1.0 * branch_points + 0.1 * open_count, 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": {
                "rows": height,
                "cols": width,
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "reachable_cells": reachable,
                "is_connected": reachable == open_count,
            },
            "start_point": list(start),
            "end_point": end,
        }

    def _normalize_algorithms(self, algorithms) -> List[str]:
        """Validate and de-duplicate the algorithm list."""
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        normalized: List[str] = []
        for name in algorithms:
            key = name.lower() if isinstance(name, str) else None
            if key not in self.SUPPORTED:
                raise ValueError(f"unsupported algorithm {name!r}; choose from {list(self.SUPPORTED)}")
            if key not in normalized:
                normalized.append(key)
        return normalized

    @staticmethod
    def _recommend(results: Dict[str, Dict[str, Any]]) -> List[str]:
        """Produce human-readable recommendations from the comparison results."""
        found = {name: res for name, res in results.items() if res["found_solution"]}
        if not found:
            return ["No algorithm found a path; check connectivity between start and end points."]

        recs: List[str] = []
        fastest = min(found, key=lambda a: found[a]["avg_time"])
        recs.append(f"Fastest search: {fastest} (average {found[fastest]['avg_time']:.6f} s)")

        least = min(found, key=lambda a: found[a]["explored_nodes"])
        recs.append(f"Fewest explored nodes: {least} ({found[least]['explored_nodes']} nodes)")

        shortest = min(found[a]["path_length"] for a in found)
        optimal = [a for a in found if found[a]["path_length"] == shortest]
        recs.append(f"Shortest path length: {shortest} achieved by {', '.join(optimal)}")

        best = min(optimal, key=lambda a: found[a]["explored_nodes"])
        recs.append(
            f"Recommended algorithm: {best} (optimal path with the fewest explored nodes among optimal solvers)"
        )
        if "dfs" in found and "dfs" not in optimal:
            recs.append("dfs returns a valid but longer path; use it only when any valid path is acceptable")
        if "astar" in optimal:
            recs.append("astar is preferred for large or complex mazes")
        return recs

    @staticmethod
    def _difficulty(score: float) -> str:
        """Map a complexity score to a difficulty label."""
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return "Expert"

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        """Return the standard failure report."""
        return {
            "success": False,
            "error": message,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }
