"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_matrix, count_components, open_neighbors
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms over repeated runs."""

    name = "PerformanceAnalyzer"

    def __init__(self) -> None:
        self.iterations = 1
        self._finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: List[str],
        iterations: int,
    ) -> Dict[str, Any]:
        """Run each algorithm ``iterations`` times and build a report.

        Returns:
            dict with keys success, error, iterations, algorithms, results,
            time_statistics, explored_nodes_comparison, path_length_comparison,
            recommended_algorithm, recommendations (list[str]) and report (str).
        """
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure("iterations must be a positive integer")
        if algorithms is None or isinstance(algorithms, str):
            return self._failure("algorithms must be a non-empty list of algorithm names")
        try:
            names = [str(a).strip().lower() for a in algorithms]
        except TypeError:
            return self._failure("algorithms must be a non-empty list of algorithm names")
        if not names:
            return self._failure("algorithms must be a non-empty list of algorithm names")
        unknown = [n for n in names if n not in PathFinder.ALGORITHMS]
        if unknown:
            return self._failure(f"unknown algorithms: {unknown}; choose from {list(PathFinder.ALGORITHMS)}")

        matrix, error = check_matrix(maze_matrix)
        if error is not None:
            return self._failure(error)

        self.iterations = int(iterations)
        unique = list(dict.fromkeys(names))
        results: Dict[str, Dict[str, Any]] = {}
        for name in unique:
            times: List[float] = []
            last: Optional[Dict[str, Any]] = None
            for _ in range(self.iterations):
                run = self._finder.solve(name, matrix, start_point, end_point)
                if run["error"]:
                    return self._failure(f"{name}: {run['error']}")
                times.append(run["search_time"])
                last = run
            arr = np.asarray(times, dtype=float)
            results[name] = {
                "found_solution": bool(last["found_solution"]),
                "path_length": int(last["path_length"]),
                "explored_nodes_count": int(last["explored_nodes_count"]),
                "time_statistics": {
                    "mean": float(arr.mean()),
                    "min": float(arr.min()),
                    "max": float(arr.max()),
                    "std": float(arr.std()),
                },
            }

        recommendations, recommended = self._recommend(results, unique)
        time_stats = {n: results[n]["time_statistics"] for n in unique}
        explored = {n: results[n]["explored_nodes_count"] for n in unique}
        lengths = {n: results[n]["path_length"] for n in unique}
        report_text = self._format_report(results, unique, recommendations)
        return {
            "success": True,
            "error": None,
            "iterations": self.iterations,
            "algorithms": unique,
            "results": results,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
            "report": report_text,
        }

    @staticmethod
    def _recommend(results: Dict[str, Dict[str, Any]], names: List[str]) -> Tuple[List[str], Optional[str]]:
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            return (
                ["No algorithm found a path; verify that the maze is connected and endpoints are open."],
                None,
            )
        mean_time = {n: results[n]["time_statistics"]["mean"] for n in found}
        shortest = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == shortest]
        fastest = min(found, key=lambda n: mean_time[n])
        fewest = min(found, key=lambda n: results[n]["explored_nodes_count"])
        best = min(optimal, key=lambda n: (mean_time[n], results[n]["explored_nodes_count"]))

        recs = [
            f"Shortest path length is {shortest} cells; algorithms that find it: {', '.join(optimal)}.",
            f"Fastest on average: {fastest} ({mean_time[fastest]:.6f} s).",
            f"Fewest explored nodes: {fewest} ({results[fewest]['explored_nodes_count']} nodes).",
            f"Recommended algorithm: {best} (optimal path with the best time among optimal solvers).",
        ]
        for n in found:
            if n not in optimal:
                recs.append(f"{n} does not return the shortest path; avoid it when optimality matters.")
        return recs, best

    @staticmethod
    def _format_report(results: Dict[str, Dict[str, Any]], names: List[str], recommendations: List[str]) -> str:
        lines = ["Algorithm performance comparison"]
        for n in names:
            r = results[n]
            t = r["time_statistics"]
            lines.append(
                f"{n:<6} found={r['found_solution']} path_length={r['path_length']} "
                f"explored={r['explored_nodes_count']} mean={t['mean']:.6f}s "
                f"min={t['min']:.6f}s max={t['max']:.6f}s"
            )
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "algorithms": [],
            "results": {},
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "recommended_algorithm": None,
            "recommendations": [],
            "report": "",
        }


class ComplexityEvaluator:
    """Compute structural statistics and a complexity score for a maze."""

    name = "ComplexityEvaluator"

    def evaluate(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate a maze.

        Returns:
            dict with keys success, error, complexity_score (float),
            branch_points (int), dead_ends (int), difficulty_level (str),
            path_length (int) and statistics (dict).
        """
        matrix, error = check_matrix(maze_matrix)
        if error is not None:
            return self._failure(error)

        rows, cols = matrix.shape
        grid = matrix.tolist()
        open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == 0]
        if not open_cells:
            return self._failure("maze contains no open cells")

        branch = 0
        dead = 0
        for r, c in open_cells:
            degree = len(open_neighbors(grid, rows, cols, r, c))
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        open_count = len(open_cells)
        start = open_cells[0]
        end = open_cells[-1]
        search = BFSSolver().solve(matrix, list(start), list(end))
        path_length = search.path_length if search.found_solution else 0

        branch_density = branch / open_count
        dead_density = dead / open_count
        score = 0.5 * path_length + math.sqrt(open_count) * (1.0 + branch_density + dead_density)
        score = round(score, 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "branch_points": branch,
            "dead_ends": dead,
            "difficulty_level": self._difficulty(score),
            "path_length": path_length,
            "statistics": {
                "rows": rows,
                "cols": cols,
                "open_cells": open_count,
                "wall_cells": rows * cols - open_count,
                "path_length": path_length,
                "branch_points": branch,
                "dead_ends": dead,
                "connected_components": count_components(grid, rows, cols),
                "branch_density": round(branch_density, 4),
                "dead_end_density": round(dead_density, 4),
            },
        }

    @staticmethod
    def _difficulty(score: float) -> str:
        if score < 15:
            return "easy"
        if score < 30:
            return "medium"
        if score < 50:
            return "hard"
        return "expert"

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "path_length": 0,
            "statistics": {},
        }
