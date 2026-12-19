"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
from typing import Dict, List, Optional

import numpy as np

from algorithms.base import bfs_distances, ensure_maze_array, neighbors, parse_point
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks pathfinders and evaluates maze complexity."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, iterations: int = 3) -> None:
        self.iterations = self._check_iterations(iterations)

    @staticmethod
    def _check_iterations(value) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
            raise ValueError(f"iterations must be a positive integer, got {value!r}")
        return int(value)

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms: Optional[List[str]] = None,
                           iterations: Optional[int] = None) -> dict:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with keys: success, error, time_stats (mean/min/max/stdev per
            algorithm), explored_nodes, path_lengths, found, recommendations
            (list[str]) and report_text.
        """
        report: Dict[str, object] = {
            "success": False,
            "error": None,
            "time_stats": {},
            "explored_nodes": {},
            "path_lengths": {},
            "found": {},
            "recommendations": [],
            "report_text": "",
        }
        try:
            iters = self.iterations if iterations is None else self._check_iterations(iterations)
            if algorithms is None:
                algos = list(self.DEFAULT_ALGORITHMS)
            elif isinstance(algorithms, str):
                algos = [algorithms]
            else:
                algos = list(algorithms)
            if not algos:
                raise ValueError("at least one algorithm must be given for comparison")

            finder = PathFinder()
            for algo in algos:
                key = str(algo).lower()
                times: List[float] = []
                explored = 0
                length = 0
                found = False
                for _ in range(iters):
                    res = finder.solve(algo, maze_matrix, start_point, end_point)
                    if not res["success"]:
                        raise ValueError(res["error"])
                    times.append(float(res["search_time"]))
                    explored = int(res["explored_nodes_count"])
                    length = int(res["path_length"])
                    found = bool(res["found_solution"])
                report["time_stats"][key] = {
                    "mean": statistics.mean(times),
                    "min": min(times),
                    "max": max(times),
                    "stdev": statistics.pstdev(times),
                }
                report["explored_nodes"][key] = explored
                report["path_lengths"][key] = length
                report["found"][key] = found

            report["recommendations"] = self._build_recommendations(report)
            report["report_text"] = self._format_report(report)
            report["success"] = True
        except ValueError as exc:
            report["error"] = str(exc)
        return report

    @staticmethod
    def _build_recommendations(report: dict) -> List[str]:
        time_stats = report["time_stats"]
        explored = report["explored_nodes"]
        lengths = report["path_lengths"]
        found = [a for a, ok in report["found"].items() if ok]
        if not found:
            return ["No compared algorithm found a path; check connectivity and start/end points."]

        recs: List[str] = []
        min_len = min(lengths[a] for a in found)
        optimal = [a for a in found if lengths[a] == min_len]
        best = min(optimal, key=lambda a: (time_stats[a]["mean"], explored[a]))
        recs.append(
            f"Recommended algorithm: {best.upper()} - optimal path length {min_len} "
            f"with mean time {time_stats[best]['mean']:.6f}s"
        )
        fastest = min(found, key=lambda a: time_stats[a]["mean"])
        if fastest != best:
            recs.append(f"Fastest overall: {fastest.upper()} ({time_stats[fastest]['mean']:.6f}s mean)")
        fewest = min(found, key=lambda a: explored[a])
        recs.append(f"Fewest nodes explored: {fewest.upper()} ({explored[fewest]} nodes)")
        for a in found:
            if a not in optimal:
                recs.append(
                    f"{a.upper()} path is {lengths[a] - min_len} steps longer than optimal; "
                    "prefer BFS or A* when the shortest path matters"
                )
        if "bfs" in found and "astar" in found and explored["bfs"] > 0:
            reduction = 100.0 * (1.0 - explored["astar"] / explored["bfs"])
            recs.append(f"A* explored {reduction:.1f}% fewer nodes than BFS")
        return recs

    @staticmethod
    def _format_report(report: dict) -> str:
        lines = [
            "Algorithm comparison report",
            f"{'algo':<8}{'mean(s)':>12}{'min(s)':>12}{'max(s)':>12}{'explored':>10}{'path':>8}",
        ]
        for algo, stats in report["time_stats"].items():
            lines.append(
                f"{algo:<8}{stats['mean']:>12.6f}{stats['min']:>12.6f}{stats['max']:>12.6f}"
                f"{report['explored_nodes'][algo]:>10}{report['path_lengths'][algo]:>8}"
            )
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in report["recommendations"])
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Compute structural statistics and a complexity score.

        Score = 0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends.
        Difficulty: <10 Easy, <30 Medium, <60 Hard, otherwise Expert.

        Returns:
            dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, open_cells, shape.
        """
        report: Dict[str, object] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "Unknown",
            "open_cells": 0,
            "shape": None,
        }
        try:
            arr = ensure_maze_array(maze_matrix)
            rows, cols = arr.shape
            open_positions = [(r, c) for r in range(rows) for c in range(cols) if arr[r, c] == 0]
            if not open_positions:
                raise ValueError("maze has no open (path) cells")

            start = open_positions[0] if start_point is None else parse_point(start_point, "start_point", arr.shape)
            if arr[start] != 0:
                raise ValueError(f"start_point {list(start)} is a wall")
            dist = bfs_distances(arr, start)

            if end_point is None:
                idx = np.unravel_index(int(np.argmax(dist)), dist.shape)
                end = (int(idx[0]), int(idx[1]))
            else:
                end = parse_point(end_point, "end_point", arr.shape)
                if arr[end] != 0:
                    raise ValueError(f"end_point {list(end)} is a wall")
            if dist[end] < 0:
                raise ValueError("end_point is not reachable from start_point")

            path_length = int(dist[end])
            branch_points = 0
            dead_ends = 0
            for pos in open_positions:
                degree = sum(1 for _ in neighbors(arr, pos))
                if degree == 1:
                    dead_ends += 1
                elif degree >= 3:
                    branch_points += 1

            score = round(0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends, 2)
            if score < 10:
                level = "Easy"
            elif score < 30:
                level = "Medium"
            elif score < 60:
                level = "Hard"
            else:
                level = "Expert"

            report.update({
                "success": True,
                "complexity_score": float(score),
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "difficulty_level": level,
                "open_cells": len(open_positions),
                "shape": [int(rows), int(cols)],
            })
        except ValueError as exc:
            report["error"] = str(exc)
        return report
