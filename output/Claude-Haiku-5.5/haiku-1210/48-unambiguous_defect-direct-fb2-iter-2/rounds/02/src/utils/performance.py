"""Algorithm comparison and maze complexity evaluation."""

import statistics
from typing import Optional

import numpy as np

from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
)
from maze_validator import MazeValidator
from path_finder import SOLVERS, PathFinder, normalize_algorithm_name
from utils.grid import farthest_open_cell, parse_point


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self.pathfinder = PathFinder()
        self.validator = MazeValidator()

    @staticmethod
    def _failure(message: str) -> dict:
        return {"success": False, "error": message, "results": {},
                "comparison": {}, "report": "", "recommendations": []}

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=DEFAULT_ITERATIONS,
    ) -> dict:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error, results (per algorithm statistics),
            comparison (fastest / fewest_explored / shortest_path), report (text)
            and recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = DEFAULT_ALGORITHMS
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            algorithms = list(algorithms)
        except TypeError:
            return self._failure("algorithms must be a list of algorithm names")
        if not algorithms:
            return self._failure("no algorithms specified")
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure("iterations must be a positive integer")

        arr, errors = self.validator.inspect_matrix(maze_matrix)
        if arr is None:
            return self._failure("invalid maze matrix: " + "; ".join(errors))
        try:
            sp = parse_point(start_point)
            ep = parse_point(end_point)
        except ValueError as exc:
            return self._failure(f"invalid point: {exc}")
        point_errors = self.validator.check_points(arr, sp, ep)
        if point_errors:
            return self._failure("; ".join(point_errors))

        names = []
        for algo in algorithms:
            name = normalize_algorithm_name(algo)
            if name not in SOLVERS:
                return self._failure(f"unsupported algorithm {algo!r}; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self.pathfinder.solve(name, arr, sp, ep)
                if not res["success"]:
                    return self._failure(res["error"])
                times.append(res["search_time"])
                last = res
            results[name] = {
                "found_solution": last["found_solution"],
                "path_length": last["path_length"],
                "explored_nodes_count": last["explored_nodes_count"],
                "avg_time": float(statistics.mean(times)),
                "min_time": float(min(times)),
                "max_time": float(max(times)),
                "std_time": float(statistics.pstdev(times)),
                "iterations": int(iterations),
            }

        found = [n for n in names if results[n]["found_solution"]]
        comparison = {"fastest": None, "fewest_explored": None, "shortest_path": None}
        recommendations = []
        if not found:
            recommendations.append(
                "No algorithm found a path between the given start and end points; "
                "check that both points are open and connected."
            )
        else:
            fastest = min(found, key=lambda n: results[n]["avg_time"])
            fewest = min(found, key=lambda n: results[n]["explored_nodes_count"])
            shortest = min(found, key=lambda n: results[n]["path_length"])
            comparison.update({"fastest": fastest, "fewest_explored": fewest, "shortest_path": shortest})

            recommendations.append(
                f"{fastest} had the lowest average search time "
                f"({results[fastest]['avg_time']:.6f}s); choose it when runtime matters most."
            )
            recommendations.append(
                f"{fewest} explored the fewest nodes ({results[fewest]['explored_nodes_count']}); "
                "choose it when search effort or memory is the main concern."
            )
            lengths = {results[n]["path_length"] for n in found}
            if len(lengths) == 1:
                recommendations.append(
                    f"All algorithms found paths of equal length ({lengths.pop()}); any of them can be used."
                )
            else:
                min_len = results[shortest]["path_length"]
                recommendations.append(
                    f"Shortest path length is {min_len} (found by {shortest}). When an optimal path is "
                    "required, use BFS or A*."
                )
                if "dfs" in found and results["dfs"]["path_length"] > min_len:
                    recommendations.append(
                        f"DFS returned a longer path ({results['dfs']['path_length']}); it is suitable for "
                        "single-path scenarios with low memory usage."
                    )
            if "bfs" in found and "astar" in found and results["bfs"]["explored_nodes_count"] > 0:
                ratio = results["astar"]["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
                comparison["explored_ratio_astar_vs_bfs"] = round(ratio, 4)
                if ratio <= 0.8:
                    recommendations.append(
                        f"A* explored {ratio:.0%} of the nodes BFS explored; prefer A* for large or complex mazes."
                    )
                else:
                    recommendations.append(
                        f"On this maze A* explored {ratio:.0%} of BFS's nodes; BFS is a fine choice for small mazes."
                    )

        report = self._format_report(names, results)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "report": report,
            "recommendations": recommendations,
        }

    @staticmethod
    def _format_report(names, results) -> str:
        header = (f"{'Algorithm':<10}{'Found':<8}{'Avg time (s)':<16}"
                  f"{'Explored':<12}{'Path length':<12}")
        lines = ["Algorithm performance comparison", header, "-" * len(header)]
        for name in names:
            r = results[name]
            lines.append(
                f"{name:<10}{str(r['found_solution']):<8}{r['avg_time']:<16.6f}"
                f"{r['explored_nodes_count']:<12}{r['path_length']:<12}"
            )
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix) -> dict:
        """Compute structural statistics and a complexity score for a maze.

        The score combines open cell count (size), the diameter of the open
        region (path length), branch points (>= 3 open neighbours) and dead
        ends (exactly 1 open neighbour), weighted by COMPLEXITY_WEIGHTS.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics.
        """
        arr, errors = self.validator.inspect_matrix(maze_matrix)
        if arr is None:
            return {"success": False, "error": "invalid maze matrix: " + "; ".join(errors),
                    "complexity_score": None, "difficulty": None, "statistics": {}}

        check = self.validator.validate(arr)
        if not check["valid"]:
            return {"success": False, "error": "maze must be valid before evaluation: " + check["message"],
                    "complexity_score": None, "difficulty": None, "statistics": {}}

        open_mask = arr == 0
        open_cells = int(np.count_nonzero(open_mask))
        padded = np.pad(open_mask.astype(np.int64), 1)
        neighbours = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                      + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.sum(open_mask & (neighbours >= 3)))
        dead_ends = int(np.sum(open_mask & (neighbours == 1)))

        first = tuple(int(v) for v in np.argwhere(open_mask)[0])
        a, _ = farthest_open_cell(arr, first)
        _, path_length = farthest_open_cell(arr, a)

        w = COMPLEXITY_WEIGHTS
        score = (w["open_cells"] * open_cells
                 + w["path_length"] * path_length
                 + w["branch_points"] * branch_points
                 + w["dead_ends"] * dead_ends)
        score = round(float(score), 2)

        difficulty = DIFFICULTY_THRESHOLDS[-1][1]
        for upper, label in DIFFICULTY_THRESHOLDS:
            if score < upper:
                difficulty = label
                break

        total = int(arr.size)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "rows": int(arr.shape[0]),
                "cols": int(arr.shape[1]),
                "total_cells": total,
                "open_cells": open_cells,
                "wall_cells": total - open_cells,
                "wall_ratio": round((total - open_cells) / total, 4),
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
            },
        }
