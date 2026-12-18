"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.common import bfs_distances, prepare_search
from maze_validator import MazeValidator
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst-case stack plus O(V) parent/visited records",
    "bfs": "O(V) queue plus O(V) parent/visited records",
    "astar": "O(V) open set plus O(V) g-score/parent/closed records",
}


def _failure(message: str) -> Dict[str, Any]:
    return {"success": False, "error": message, "results": {}, "comparison": {},
            "comparison_data": {}, "report": "", "recommendations": []}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a given maze."""

    def __init__(self, iterations: int = 3) -> None:
        self.iterations = iterations
        self.path_finder = PathFinder()

    def _peak_memory(self, name: str, maze: np.ndarray, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.path_finder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return int(peak)

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: Optional[int] = None) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error, results (per algorithm), comparison,
            comparison_data, report (text), recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = ["dfs", "bfs", "astar"]
        iters = self.iterations if iterations is None else iterations
        if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
            return _failure(f"iterations must be a positive integer, got {iters!r}")
        if not isinstance(algorithms, (list, tuple)):
            return _failure("algorithms must be a list of algorithm names")

        names: List[str] = []
        for alg in algorithms:
            if not isinstance(alg, str) or alg.lower() not in PathFinder.ALGORITHMS:
                return _failure(f"unsupported algorithm {alg!r}; choose from "
                                f"{tuple(PathFinder.ALGORITHMS)}")
            if alg.lower() not in names:
                names.append(alg.lower())
        if len(names) < 2:
            return _failure("at least two distinct algorithms are required for comparison")

        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return _failure(error)
        maze = np.asarray(maze_matrix)

        results: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times: List[float] = []
            last: Dict[str, Any] = {}
            for _ in range(int(iters)):
                last = self.path_finder.solve(name, maze, start, end)
                times.append(last["search_time"])
            results[name] = {
                "found_solution": last["found_solution"],
                "avg_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "explored_nodes": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "peak_memory_bytes": self._peak_memory(name, maze, start, end),
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        comparison = self._build_comparison(results, names)
        recommendations = self._build_recommendations(results, comparison)
        report = self._format_report(results, names, int(iters), recommendations)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "comparison_data": results,
            "report": report,
            "recommendations": recommendations,
        }

    @staticmethod
    def _build_comparison(results: Dict[str, Dict[str, Any]], names: List[str]) -> Dict[str, Any]:
        found = [n for n in names if results[n]["found_solution"]]
        comparison: Dict[str, Any] = {
            "explored_nodes": {n: results[n]["explored_nodes"] for n in names},
            "path_length": {n: results[n]["path_length"] for n in names},
            "avg_time": {n: results[n]["avg_time"] for n in names},
            "found": found,
            "fastest": None,
            "fewest_nodes": None,
            "lowest_memory": None,
            "shortest_path_length": None,
            "shortest_algorithms": [],
        }
        if found:
            comparison["fastest"] = min(found, key=lambda n: results[n]["avg_time"])
            comparison["fewest_nodes"] = min(found, key=lambda n: results[n]["explored_nodes"])
            comparison["lowest_memory"] = min(found, key=lambda n: results[n]["peak_memory_bytes"])
            shortest = min(results[n]["path_length"] for n in found)
            comparison["shortest_path_length"] = shortest
            comparison["shortest_algorithms"] = [n for n in found
                                                 if results[n]["path_length"] == shortest]
        return comparison

    @staticmethod
    def _build_recommendations(results: Dict[str, Dict[str, Any]],
                               comparison: Dict[str, Any]) -> List[str]:
        recs: List[str] = []
        found = comparison["found"]
        if not found:
            return ["No compared algorithm found a path between the given start and end "
                    "points; check the maze connectivity."]

        shortest = comparison["shortest_path_length"]
        optimal = comparison["shortest_algorithms"]
        if any(n in optimal for n in ("bfs", "astar")):
            names = " or ".join(n.upper() for n in optimal if n in ("bfs", "astar"))
            recs.append(f"For guaranteed shortest paths (length {shortest}) use {names}; "
                        "BFS is suitable for finding shortest paths in multi-path mazes.")
        if "dfs" in found and results["dfs"]["path_length"] > shortest:
            dfs_len = results["dfs"]["path_length"]
            extra = 100.0 * (dfs_len - shortest) / max(shortest, 1)
            recs.append(f"DFS path length {dfs_len} is {extra:.1f}% longer than optimal; "
                        "DFS suits quickly finding any single path with low memory use.")
        if "astar" in found and "bfs" in found:
            a_nodes = results["astar"]["explored_nodes"]
            b_nodes = results["bfs"]["explored_nodes"]
            if a_nodes < b_nodes:
                saving = 100.0 * (1.0 - a_nodes / max(b_nodes, 1))
                recs.append(f"A* explored {a_nodes} nodes versus BFS {b_nodes} "
                            f"({saving:.1f}% fewer); A* is suitable for complex mazes.")
            else:
                recs.append(f"On this maze A* explored {a_nodes} nodes versus BFS {b_nodes}; "
                            "BFS is simple and sufficient for small or open mazes.")
        fastest = comparison["fastest"]
        recs.append(f"Fastest average runtime: {fastest.upper()} "
                    f"({results[fastest]['avg_time']:.6f} s).")
        lowest = comparison["lowest_memory"]
        recs.append(f"Lowest peak memory: {lowest.upper()} "
                    f"({results[lowest]['peak_memory_bytes']} bytes); prefer it when memory "
                    "is constrained.")
        return recs

    @staticmethod
    def _format_report(results: Dict[str, Dict[str, Any]], names: List[str], iters: int,
                       recommendations: List[str]) -> str:
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iters}",
            "-" * 78,
            f"{'algorithm':<10}{'avg_time(s)':>14}{'explored':>12}{'path_len':>10}"
            f"{'peak_mem(B)':>14}{'found':>8}",
        ]
        for name in names:
            r = results[name]
            lines.append(f"{name:<10}{r['avg_time']:>14.6f}{r['explored_nodes']:>12}"
                         f"{r['path_length']:>10}{r['peak_memory_bytes']:>14}"
                         f"{str(r['found_solution']):>8}")
        lines.append("")
        lines.append("Space complexity:")
        for name in names:
            lines.append(f"  {name}: {results[name]['space_complexity']}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"  - {rec}" for rec in recommendations)
        return "\n".join(lines)


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends."""

    def __init__(self, name: str = "ComplexityEvaluator") -> None:
        self.name = name

    @staticmethod
    def _difficulty(score: float) -> str:
        if score < 30:
            return "Easy"
        if score < 80:
            return "Medium"
        if score < 160:
            return "Hard"
        return "Expert"

    def evaluate(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate a maze.

        The start is the first open cell in row-major order; the end is the
        cell farthest from it (by BFS steps). Complexity score is:
            path_length + 0.5 * (branch_points + dead_ends) + 0.02 * open_cells

        Returns:
            dict with success, complexity_score, path_length, branch_points,
            dead_ends, difficulty_level, open_cells, start_point, end_point, error.
        """
        report = MazeValidator(check_connectivity=False).validate(maze_matrix)
        if not report["valid"]:
            return {"success": False, "error": "; ".join(report["error_messages"])}

        grid = np.asarray(maze_matrix) == 0
        padded = np.pad(grid, 1, constant_values=False).astype(np.int32)
        neighbor_counts = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                           + padded[1:-1, :-2] + padded[1:-1, 2:])
        open_neighbors = neighbor_counts[grid]
        branch_points = int(np.count_nonzero(open_neighbors >= 3))
        dead_ends = int(np.count_nonzero(open_neighbors == 1))
        open_cells = int(np.count_nonzero(grid))

        first = np.argwhere(grid)[0]
        start = (int(first[0]), int(first[1]))
        distances = bfs_distances(grid, start)
        end = max(distances, key=distances.get)
        path_result = AStarSolver().solve(np.asarray(maze_matrix), start, end)
        path_length = int(path_result.path_length)

        score = round(path_length + 0.5 * (branch_points + dead_ends) + 0.02 * open_cells, 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": self._difficulty(score),
            "open_cells": open_cells,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }
