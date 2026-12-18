"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms import bfs_solver
from algorithms.common import count_components, find_farthest, to_maze_array
from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    PASSAGE,
    SOLVER_ALGORITHMS,
    normalize_algorithm_name,
)
from path_finder import PathFinder
from algorithms.common import is_int


class PerformanceAnalyzer:
    """Benchmarks search algorithms and scores maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=DEFAULT_ITERATIONS,
    ):
        """Run several algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: maze as an ndarray of 0/1 values.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.
            algorithms: list of "dfs", "bfs", "astar" (default: all three).
            iterations: positive number of timed repetitions per algorithm.

        Returns:
            dict with success, error, results (per algorithm statistics),
            report (time, explored-node and path-length comparisons),
            comparison (best algorithm per metric) and recommendations (list of str).
        """
        if algorithms is None:
            algorithms = SOLVER_ALGORITHMS
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not is_int(iterations) or iterations < 1:
            return self._error("iterations must be a positive integer")
        try:
            names = [normalize_algorithm_name(a, SOLVER_ALGORITHMS) for a in algorithms]
        except (TypeError, ValueError) as exc:
            return self._error(str(exc) if isinstance(exc, ValueError) else "algorithms must be a list of names")
        names = list(dict.fromkeys(names))
        if not names:
            return self._error("at least one algorithm must be specified")

        results = {}
        for name in names:
            results[name] = self._benchmark(name, maze_matrix, start_point, end_point, int(iterations))

        valid = [n for n in names if results[n]["error"] is None]
        if not valid:
            first_error = results[names[0]]["error"]
            return {
                "success": False,
                "error": first_error,
                "results": results,
                "report": {},
                "comparison": {},
                "recommendations": [f"Fix the input errors before comparing algorithms: {first_error}"],
            }

        found = [n for n in valid if results[n]["found_solution"]]
        report = {
            "time_performance": {
                n: {
                    "avg_search_time": results[n]["avg_search_time"],
                    "min_search_time": results[n]["min_search_time"],
                    "max_search_time": results[n]["max_search_time"],
                }
                for n in valid
            },
            "explored_nodes": {n: results[n]["avg_explored_nodes"] for n in valid},
            "path_lengths": {n: results[n]["path_length"] for n in valid},
        }
        comparison = {
            "fastest": min(valid, key=lambda n: results[n]["avg_search_time"]),
            "fewest_explored_nodes": min(valid, key=lambda n: results[n]["avg_explored_nodes"]),
            "shortest_path": min(found, key=lambda n: results[n]["path_length"]) if found else None,
        }
        recommendations = self._recommendations(results, valid, found, comparison)
        return {
            "success": True,
            "error": None,
            "results": results,
            "report": report,
            "comparison": comparison,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The start is the first passable cell in row-major order and the end is
        the cell farthest from it. The complexity score (0-100) combines the
        shortest path length, branch point density and dead end density.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (path_length, branch_points, dead_ends, open_cells, connected_regions).
        """
        try:
            grid = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty": None, "statistics": {}}

        passable = (grid == PASSAGE).astype(np.int32)
        open_cells = int(passable.sum())
        if open_cells == 0:
            return {"success": False, "error": "maze has no passable cells",
                    "complexity_score": None, "difficulty": None, "statistics": {}}

        first = np.argwhere(grid == PASSAGE)[0]
        start = (int(first[0]), int(first[1]))
        end = find_farthest(grid, start)
        path_result = bfs_solver.solve(grid, [start[0], start[1]], [end[0], end[1]])
        path_length = path_result["path_length"] if path_result["found_solution"] else 0

        padded = np.pad(passable, 1, mode="constant")
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        ) * passable
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))
        regions = count_components(grid)

        path_ratio = path_length / open_cells
        branch_ratio = branch_points / open_cells
        dead_ratio = dead_ends / open_cells
        score = 100.0 * (
            0.5 * min(1.0, 2.0 * path_ratio)
            + 0.3 * min(1.0, 4.0 * branch_ratio)
            + 0.2 * min(1.0, 4.0 * dead_ratio)
        )
        score = round(score, 2)
        difficulty = self._difficulty(score)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "connected_regions": regions,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            },
        }

    def _benchmark(self, name, maze_matrix, start_point, end_point, iterations):
        times, explored = [], []
        path_length, found, error = 0, True, None
        for _ in range(iterations):
            result = self._finder.solve(name, maze_matrix, start_point, end_point)
            if result.get("error"):
                error = result["error"]
                break
            times.append(result["search_time"])
            explored.append(result["explored_nodes_count"])
            path_length = result["path_length"]
            found = found and result["found_solution"]
        if error is not None:
            return {
                "algorithm": name, "error": error, "found_solution": False,
                "iterations": iterations, "avg_search_time": None, "min_search_time": None,
                "max_search_time": None, "avg_explored_nodes": None, "path_length": 0,
            }
        return {
            "algorithm": name,
            "error": None,
            "found_solution": found,
            "iterations": iterations,
            "avg_search_time": float(np.mean(times)),
            "min_search_time": float(np.min(times)),
            "max_search_time": float(np.max(times)),
            "avg_explored_nodes": float(np.mean(explored)),
            "path_length": int(path_length),
        }

    @staticmethod
    def _recommendations(results, valid, found, comparison):
        recs = []
        if not found:
            recs.append("No algorithm found a path between start and end; check maze connectivity.")
            return recs
        optimal = results[comparison["shortest_path"]]["path_length"]
        for name in found:
            length = results[name]["path_length"]
            if length > optimal:
                recs.append(
                    f"{name.upper()} returns a non-optimal path (length {length} vs optimal {optimal}); "
                    "use BFS or A* when the shortest path is required."
                )
        recs.append(
            f"Fastest on this maze: {comparison['fastest'].upper()} "
            f"(average {results[comparison['fastest']]['avg_search_time']:.6f} s)."
        )
        if "astar" in found and "bfs" in found:
            ratio = results["astar"]["avg_explored_nodes"] / max(1.0, results["bfs"]["avg_explored_nodes"])
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                    "prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    "A* did not reduce the explored node count much on this maze; "
                    "BFS is a simple and sufficient choice for small mazes."
                )
        if "dfs" in found:
            recs.append(
                "DFS uses little memory and suits single-path searches in tree-like mazes, "
                "but its path is not guaranteed to be shortest."
            )
        return recs

    @staticmethod
    def _difficulty(score):
        for threshold, label in DIFFICULTY_LEVELS:
            if score < threshold:
                return label
        return DIFFICULTY_LEVELS[-1][1]

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "report": {},
            "comparison": {},
            "recommendations": [],
        }
