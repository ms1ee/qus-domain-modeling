"""Algorithm performance comparison and maze complexity evaluation."""

import math

import numpy as np

from algorithms.base import coerce_grid, iter_open_neighbors, prepare_search
from algorithms.bfs_solver import BFSSolver
from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_LEVEL,
    PATH_VALUE,
    WALL_VALUE,
    normalize_algorithm_name,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares search algorithms and evaluates maze complexity."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.finder = PathFinder()

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        if not algorithms:
            raise ValueError("algorithms list must not be empty")
        names = []
        for algorithm in algorithms:
            key = normalize_algorithm_name(algorithm)
            if key not in PathFinder.SOLVERS:
                raise ValueError(f"unsupported search algorithm {algorithm!r}")
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _validate_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations <= 0:
            raise ValueError("iterations must be a positive integer")
        return int(iterations)

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict: success, error, iterations, time_statistics (mean/min/max seconds per algorithm),
                  nodes_explored_comparison (mean explored count), path_length_comparison,
                  found_solution, recommended_algorithm, recommendations (list[str]).
        """
        try:
            names = self._normalize_algorithms(algorithms)
            n_iter = self._validate_iterations(iterations)
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        runs = {name: {"times": [], "explored": [], "lengths": [], "found": True} for name in names}
        for _ in range(n_iter):
            for name in names:
                res = self.finder.solve(name, grid, start, end)
                if not res.get("success"):
                    return self._failure(res.get("error") or f"{name} failed")
                entry = runs[name]
                entry["times"].append(res["search_time"])
                entry["explored"].append(res["explored_nodes_count"])
                entry["lengths"].append(res["path_length"])
                entry["found"] = entry["found"] and res["found_solution"]

        time_stats = {}
        explored_cmp = {}
        length_cmp = {}
        found_cmp = {}
        for name in names:
            entry = runs[name]
            time_stats[name] = {
                "mean": float(np.mean(entry["times"])),
                "min": float(np.min(entry["times"])),
                "max": float(np.max(entry["times"])),
            }
            explored_cmp[name] = float(np.mean(entry["explored"]))
            length_cmp[name] = int(entry["lengths"][0])
            found_cmp[name] = bool(entry["found"])

        recommended, recommendations = self._recommend(names, runs, time_stats, explored_cmp, length_cmp, found_cmp, grid)
        return {
            "success": True,
            "error": None,
            "iterations": n_iter,
            "time_statistics": time_stats,
            "nodes_explored_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "found_solution": found_cmp,
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
        }

    @staticmethod
    def _recommend(names, runs, time_stats, explored_cmp, length_cmp, found_cmp, grid):
        found_names = [n for n in names if found_cmp[n]]
        if not found_names:
            return None, ["No tested algorithm found a path; check the maze connectivity and endpoints."]

        best_len = min(length_cmp[n] for n in found_names)
        optimal = [n for n in found_names if length_cmp[n] == best_len]
        best = min(optimal, key=lambda n: time_stats[n]["mean"])
        recs = [
            f"Recommended algorithm: {best} (path length {best_len} cells, "
            f"fastest among optimal solvers, mean time {time_stats[best]['mean']:.6f}s)."
        ]

        for name in found_names:
            if name not in optimal:
                extra = (length_cmp[name] - best_len) / best_len * 100.0
                recs.append(
                    f"{name} returned a path {extra:.0f}% longer than the optimal length; "
                    "avoid it when the shortest path matters."
                )

        if "astar" in found_names and "bfs" in found_names and explored_cmp["bfs"] > 0:
            ratio = explored_cmp["astar"] / explored_cmp["bfs"] * 100.0
            recs.append(f"A* explored {ratio:.0f}% of the nodes explored by BFS.")

        if "dfs" in found_names and "dfs" not in optimal:
            recs.append("DFS is memory-efficient for finding any single path but not for optimal paths.")

        if int(np.count_nonzero(grid == PATH_VALUE)) > 1000:
            recs.append("For large or complex mazes, prefer A* for the best balance of speed and optimality.")
        return best, recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate structural complexity of a maze.

        If start/end are omitted, the first and last open cells (row-major order) are used.

        Returns:
            dict: success, error, complexity_score (float), path_length (int, cells),
                  branch_points (int), dead_ends (int), open_cells (int), difficulty_level (str).
        """
        try:
            grid = coerce_grid(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}

        open_mask = grid != WALL_VALUE
        open_positions = np.argwhere(open_mask)
        open_cells = len(open_positions)
        if open_cells == 0:
            return {"success": False, "error": "maze has no open cells"}

        if start_point is None:
            start_point = (int(open_positions[0][0]), int(open_positions[0][1]))
        if end_point is None:
            end_point = (int(open_positions[-1][0]), int(open_positions[-1][1]))
        try:
            path_res = BFSSolver().solve(grid, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}
        path_length = path_res["path_length"]

        branch_points = 0
        dead_ends = 0
        for row, col in open_positions:
            degree = sum(1 for _ in iter_open_neighbors(grid, int(row), int(col)))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        size_term = 10.0 * math.log10(open_cells + 1)
        structure_term = 50.0 * (branch_points + dead_ends) / max(open_cells, 1)
        path_term = 0.5 * path_length
        score = round(size_term + structure_term + path_term, 2)

        difficulty = EXPERT_LEVEL
        for threshold, level in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = level
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": int(open_cells),
            "difficulty_level": difficulty,
        }
