"""Algorithm performance comparison and maze complexity evaluation."""

from collections import deque

import numpy as np

from algorithms.common import is_int_value, open_neighbors
from config import COMPLEXITY_WEIGHTS, DIFFICULTY_LEVELS, PATH, SUPPORTED_SOLVERS
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder or PathFinder()
        self._validator = MazeValidator()

    @staticmethod
    def _error(message):
        return {
            "error": message,
            "iterations": 0,
            "algorithms": {},
            "comparison": {},
            "recommendations": [],
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Returns a dict with keys: error, iterations, algorithms (per-algorithm
        timing, explored-node and path-length statistics), comparison (fastest,
        fewest_explored, shortest_path) and recommendations (list[str]).
        """
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of: dfs, bfs, astar")
        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_SOLVERS:
                return self._error(f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar")
            names.append(algorithm.lower())
        if not is_int_value(iterations) or iterations < 1:
            return self._error(f"iterations must be a positive integer, got {iterations!r}")

        validation = self._validator.validate_for_search(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._error("; ".join(validation["errors"]))
        grid = np.asarray(maze_matrix, dtype=np.uint8)

        results = {}
        for name in dict.fromkeys(names):
            runs = [self._finder.solve(name, grid, start_point, end_point) for _ in range(int(iterations))]
            failures = [run["error"] for run in runs if run["error"]]
            if failures:
                return self._error(f"{name} failed: {failures[0]}")
            times = [run["search_time"] for run in runs]
            last = runs[-1]
            results[name] = {
                "found_solution": all(run["found_solution"] for run in runs),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "explored_nodes_count": int(last["explored_nodes_count"]),
                "path_length": int(last["path_length"]),
                "path": last["path"],
            }

        found = [name for name in results if results[name]["found_solution"]]
        comparison = {}
        if found:
            comparison["fastest"] = min(found, key=lambda n: results[n]["avg_search_time"])
            comparison["fewest_explored"] = min(found, key=lambda n: results[n]["explored_nodes_count"])
            comparison["shortest_path"] = min(found, key=lambda n: results[n]["path_length"])
            comparison["shortest_path_length"] = results[comparison["shortest_path"]]["path_length"]

        return {
            "error": None,
            "iterations": int(iterations),
            "algorithms": results,
            "comparison": comparison,
            "recommendations": self._recommendations(results, found, comparison),
        }

    @staticmethod
    def _recommendations(results, found, comparison):
        if not found:
            return ["No algorithm found a path between start and end; verify the maze connectivity."]
        recommendations = []
        shortest = comparison["shortest_path_length"]
        for name in found:
            if results[name]["path_length"] > shortest:
                recommendations.append(
                    f"{name.upper()} returned a path of length {results[name]['path_length']}, longer than "
                    f"the optimal length {shortest}; use BFS or A* when the shortest path matters."
                )
        if "astar" in found and "bfs" in found:
            a_explored = results["astar"]["explored_nodes_count"]
            b_explored = results["bfs"]["explored_nodes_count"]
            if a_explored < b_explored:
                recommendations.append(
                    f"A* explored {a_explored} nodes versus {b_explored} for BFS; prefer A* for large or complex mazes."
                )
            else:
                recommendations.append(
                    f"A* explored {a_explored} nodes versus {b_explored} for BFS on this maze; BFS is sufficient here."
                )
        if "dfs" in found:
            recommendations.append(
                "DFS uses little memory and suits single-path mazes, but it does not guarantee the shortest path."
            )
        recommendations.append(f"Fastest on average: {comparison['fastest'].upper()}.")
        return recommendations

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze's complexity.

        If start_point is omitted, the first open cell is used. If end_point is
        omitted, the farthest open cell from the start is used.

        Returns a dict with keys: error, complexity_score (0-100),
        difficulty_level, statistics (path_length, branch_points, dead_ends,
        open_cells, total_cells).
        """
        validation = self._validator.validate_format(maze_matrix)
        if not validation["valid"]:
            return {"error": validation["message"], "complexity_score": None,
                    "difficulty_level": None, "statistics": {}}
        grid = np.asarray(maze_matrix, dtype=np.uint8)
        open_cells = [(int(r), int(c)) for r, c in np.argwhere(grid == PATH).tolist()]
        if not open_cells:
            return {"error": "maze has no open cells", "complexity_score": None,
                    "difficulty_level": None, "statistics": {}}

        if start_point is None:
            start = open_cells[0]
        else:
            check = self._validator.validate_for_search(grid, start_point, None)
            if not check["valid"]:
                return {"error": check["message"], "complexity_score": None,
                        "difficulty_level": None, "statistics": {}}
            start = tuple(check["start_point"])

        if end_point is None:
            end = self._farthest_cell(grid, start)
        else:
            check = self._validator.validate_for_search(grid, list(start), end_point)
            if not check["valid"]:
                return {"error": check["message"], "complexity_score": None,
                        "difficulty_level": None, "statistics": {}}
            end = tuple(check["end_point"])

        solution = self._finder.solve("bfs", grid, list(start), list(end))
        if not solution["found_solution"]:
            return {"error": solution["error"] or "no path between start and end",
                    "complexity_score": None, "difficulty_level": None, "statistics": {}}

        branch_points = 0
        dead_ends = 0
        for cell in open_cells:
            degree = len(open_neighbors(grid, cell))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        rows, cols = grid.shape
        path_length = solution["path_length"]
        open_count = len(open_cells)
        path_component = min(1.0, path_length / max(1, rows + cols))
        branch_component = min(1.0, branch_points / open_count * 4)
        dead_component = min(1.0, dead_ends / open_count * 4)
        score = 100.0 * (
            COMPLEXITY_WEIGHTS["path"] * path_component
            + COMPLEXITY_WEIGHTS["branch"] * branch_component
            + COMPLEXITY_WEIGHTS["dead_end"] * dead_component
        )
        score = round(score, 2)
        difficulty = next(label for bound, label in DIFFICULTY_LEVELS if score < bound)

        return {
            "error": None,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "total_cells": int(rows * cols),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            },
        }

    @staticmethod
    def _farthest_cell(grid, start):
        """Return the last cell reached by BFS from start (the farthest one)."""
        seen = {start}
        queue = deque([start])
        last = start
        while queue:
            node = queue.popleft()
            last = node
            for neighbour in open_neighbors(grid, node):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
        return last
