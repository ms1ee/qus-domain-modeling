"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import farthest_open_cell, normalize_algorithm, normalize_point
from config import DEFAULT_ITERATIONS, OPEN_VALUE
from maze_validator import MazeValidator
from path_finder import PathFinder

SEARCH_ALGORITHMS = ("dfs", "bfs", "astar")


def default_points(maze):
    """Return a default (start, end) pair: first open cell and the farthest open cell from it."""
    open_positions = np.argwhere(maze == OPEN_VALUE)
    if open_positions.size == 0:
        raise ValueError("maze contains no open cells")
    start = (int(open_positions[0][0]), int(open_positions[0][1]))
    end = farthest_open_cell(maze, start)
    return [start[0], start[1]], [end[0], end[1]]


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self.validator = MazeValidator()
        self.finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point=None,
        end_point=None,
        algorithms=SEARCH_ALGORITHMS,
        iterations=DEFAULT_ITERATIONS,
    ):
        """Benchmark algorithms on one maze.

        Args:
            maze_matrix: maze with 0 for open cells and 1 for walls.
            start_point: ``[row, col]``; defaults to the first open cell.
            end_point: ``[row, col]``; defaults to the farthest open cell.
            algorithms: iterable of ``"dfs"``, ``"bfs"``, ``"astar"``.
            iterations: positive number of repetitions per algorithm.

        Returns:
            dict with ``success``, ``error``, ``results`` (per-algorithm
            statistics), ``comparison`` (best algorithm per metric),
            ``recommendations`` (list of str) and ``report`` (formatted text).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "report": "",
        }
        try:
            names = self._normalize_algorithms(algorithms)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            arr, errors = self.validator.check_inputs(maze_matrix, start_point, end_point)
            if errors:
                raise ValueError("; ".join(errors))
            start, end = self._resolve_points(arr, start_point, end_point)

            results = {}
            for name in names:
                results[name] = self._benchmark(name, arr, start, end, int(iterations))
            comparison = self._compare(results)
            recommendations = self._recommend(results, comparison)
            report.update(
                success=True,
                results=results,
                comparison=comparison,
                recommendations=recommendations,
                report=self._format_report(results, comparison, recommendations, int(iterations)),
            )
        except Exception as exc:
            report["error"] = str(exc)
        return report

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Score the complexity of a maze.

        Returns:
            dict with ``success``, ``error``, ``complexity_score`` (0-100),
            ``difficulty`` (easy/medium/hard/expert), ``path_length``,
            ``open_cells``, ``branch_points`` (open cells with >=3 open
            neighbours) and ``dead_ends`` (open cells with exactly 1).
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "path_length": 0,
            "open_cells": 0,
            "branch_points": 0,
            "dead_ends": 0,
        }
        try:
            arr, errors = self.validator.check_inputs(maze_matrix, start_point, end_point)
            if errors:
                raise ValueError("; ".join(errors))
            start, end = self._resolve_points(arr, start_point, end_point)
            search = self.finder.solve("bfs", arr, start, end)
            if search["error"]:
                raise ValueError(search["error"])
            if not search["found_solution"]:
                raise ValueError("no path between start and end; complexity cannot be scored")

            open_mask = arr == OPEN_VALUE
            open_cells = int(np.count_nonzero(open_mask))
            padded = np.pad(open_mask.astype(np.int16), 1)
            degree = (
                padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
            )[open_mask]
            branch_points = int(np.count_nonzero(degree >= 3))
            dead_ends = int(np.count_nonzero(degree == 1))
            path_length = int(search["path_length"])

            path_ratio = min(1.0, 2.0 * path_length / open_cells)
            branch_ratio = min(1.0, 5.0 * branch_points / open_cells)
            dead_ratio = min(1.0, 5.0 * dead_ends / open_cells)
            score = 100.0 * (0.5 * path_ratio + 0.3 * branch_ratio + 0.2 * dead_ratio)

            if score < 25:
                difficulty = "easy"
            elif score < 50:
                difficulty = "medium"
            elif score < 75:
                difficulty = "hard"
            else:
                difficulty = "expert"

            report.update(
                success=True,
                complexity_score=round(score, 2),
                difficulty=difficulty,
                path_length=path_length,
                open_cells=open_cells,
                branch_points=branch_points,
                dead_ends=dead_ends,
            )
        except Exception as exc:
            report["error"] = str(exc)
        return report

    def _benchmark(self, name, arr, start, end, iterations):
        times, explored = [], []
        found_all = True
        path_length = 0
        for _ in range(iterations):
            res = self.finder.solve(name, arr, start, end)
            if res["error"]:
                raise ValueError(f"{name} failed: {res['error']}")
            times.append(res["search_time"])
            explored.append(res["explored_nodes_count"])
            found_all = found_all and res["found_solution"]
            path_length = res["path_length"]
        return {
            "algorithm": name,
            "found_solution": bool(found_all),
            "iterations": iterations,
            "avg_search_time": float(np.mean(times)),
            "min_search_time": float(np.min(times)),
            "max_search_time": float(np.max(times)),
            "avg_explored_nodes": float(np.mean(explored)),
            "path_length": int(path_length),
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            raise ValueError("algorithms must be a non-empty list of 'dfs', 'bfs' or 'astar'")
        names = []
        for algorithm in algorithms:
            key = normalize_algorithm(algorithm, SEARCH_ALGORITHMS)
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _resolve_points(arr, start_point, end_point):
        default_start, default_end = default_points(arr)
        start = normalize_point(start_point, "start_point") if start_point is not None else default_start
        end = normalize_point(end_point, "end_point") if end_point is not None else default_end
        return start, end

    @staticmethod
    def _compare(results):
        found = {name: r for name, r in results.items() if r["found_solution"]}
        comparison = {"fastest": None, "fewest_explored": None, "shortest_path": None}
        if found:
            comparison["fastest"] = min(found, key=lambda n: found[n]["avg_search_time"])
            comparison["fewest_explored"] = min(found, key=lambda n: found[n]["avg_explored_nodes"])
            comparison["shortest_path"] = min(found, key=lambda n: found[n]["path_length"])
        return comparison

    @staticmethod
    def _recommend(results, comparison):
        found = [name for name, r in results.items() if r["found_solution"]]
        if not found:
            return ["No algorithm found a path: check the start/end points and maze connectivity."]
        recs = []
        if "astar" in found and "bfs" in found and results["bfs"]["avg_explored_nodes"] > 0:
            ratio = results["astar"]["avg_explored_nodes"] / results["bfs"]["avg_explored_nodes"]
            recs.append(
                f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS while guaranteeing "
                "an optimal path; prefer A* for large or complex mazes."
            )
        if "bfs" in found and "dfs" in found and results["dfs"]["path_length"] > results["bfs"]["path_length"]:
            extra = (results["dfs"]["path_length"] - results["bfs"]["path_length"]) / results["bfs"]["path_length"] * 100
            recs.append(
                f"DFS path is {extra:.1f}% longer than the shortest path; use BFS or A* "
                "when optimality matters."
            )
        if "dfs" in found:
            recs.append(
                "DFS keeps only the current branch on its stack, so it uses little memory "
                "and suits single-path scenarios."
            )
        if "bfs" in found:
            recs.append("BFS guarantees the shortest path and suits multi-path mazes, at the cost of exploring more nodes.")
        if comparison.get("fastest"):
            recs.append(f"'{comparison['fastest']}' had the lowest average search time on this maze.")
        return recs

    @staticmethod
    def _format_report(results, comparison, recommendations, iterations):
        lines = [
            f"Algorithm performance comparison ({iterations} iteration(s))",
            "-" * 72,
            f"{'algorithm':<12}{'found':<8}{'avg time (s)':<16}{'avg explored':<16}{'path length':<12}",
        ]
        for name, r in results.items():
            lines.append(
                f"{name:<12}{str(r['found_solution']):<8}{r['avg_search_time']:<16.6f}"
                f"{r['avg_explored_nodes']:<16.1f}{r['path_length']:<12}"
            )
        lines.append("")
        lines.append("Comparison:")
        for key, value in comparison.items():
            lines.append(f"  {key}: {value if value else 'n/a'}")
        lines.append("Recommendations:")
        for rec in recommendations:
            lines.append(f"  - {rec}")
        return "\n".join(lines)
