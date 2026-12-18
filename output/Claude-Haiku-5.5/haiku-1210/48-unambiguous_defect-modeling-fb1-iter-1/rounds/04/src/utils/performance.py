"""Algorithm performance comparison and maze complexity evaluation."""

import os
import sys
from typing import Any, Dict, List, Optional, Tuple

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    DEFAULT_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    DIFFICULTY_TOP_LABEL,
    PATH,
)
from algorithms.common import bfs_distances, normalize_matrix, normalize_point  # noqa: E402
from path_finder import PathFinder, normalize_algorithm_name  # noqa: E402


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations: int = DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.finder = PathFinder()

    @staticmethod
    def _check_iterations(value) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if value <= 0:
            raise ValueError(f"iterations must be positive, got {value}")
        return int(value)

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns:
            Dict with success, error, algorithms, time_statistics (mean, min,
            max, std in seconds), node_count_comparison, path_length_comparison,
            found_solution, recommended_algorithm and recommendations (list[str]).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithms": [],
            "time_statistics": {},
            "node_count_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }
        try:
            runs = self._check_iterations(self.iterations if iterations is None else iterations)
            names = list(DEFAULT_ALGORITHMS) if algorithms is None else list(algorithms)
            if not names:
                raise ValueError("at least one algorithm is required")
            normalized: List[str] = []
            for name in names:
                key = normalize_algorithm_name(name)
                if key not in normalized:
                    normalized.append(key)

            maze = normalize_matrix(maze_matrix)
            rows, cols = maze.shape
            start = normalize_point(start_point, rows, cols, "start_point")
            end = normalize_point(end_point, rows, cols, "end_point")

            for key in normalized:
                times: List[float] = []
                first: Optional[Dict[str, Any]] = None
                for _ in range(runs):
                    res = self.finder.solve(key, maze, start, end)
                    if res.get("error"):
                        raise ValueError(res["error"])
                    if first is None:
                        first = res
                    times.append(res["search_time"])
                arr = np.asarray(times, dtype=float)
                report["time_statistics"][key] = {
                    "mean": float(arr.mean()),
                    "min": float(arr.min()),
                    "max": float(arr.max()),
                    "std": float(arr.std()),
                }
                report["node_count_comparison"][key] = int(first["explored_nodes_count"])
                report["path_length_comparison"][key] = int(first["path_length"])
                report["found_solution"][key] = bool(first["found_solution"])

            report["algorithms"] = normalized
            best, recommendations = self._recommend(report)
            report["recommended_algorithm"] = best
            report["recommendations"] = recommendations
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        except Exception as exc:  # keep the caller alive on unexpected failures
            report["error"] = str(exc) or type(exc).__name__
        return report

    @staticmethod
    def _recommend(report: Dict[str, Any]) -> Tuple[Optional[str], List[str]]:
        found = [a for a in report["algorithms"] if report["found_solution"][a]]
        if not found:
            return None, ["No algorithm found a path between the start and end points; "
                          "check maze connectivity."]
        lengths = report["path_length_comparison"]
        times = report["time_statistics"]
        nodes = report["node_count_comparison"]
        min_len = min(lengths[a] for a in found)
        shortest = [a for a in found if lengths[a] == min_len]
        best = min(shortest, key=lambda a: times[a]["mean"])

        recs = [
            f"Recommended algorithm: {best.upper()} (fastest among algorithms "
            f"returning a shortest path of length {min_len})."
        ]
        for algo in shortest:
            if algo in ("bfs", "astar"):
                recs.append(f"{algo.upper()} guarantees an optimal path of length {min_len}.")
        if "dfs" in found and lengths["dfs"] > min_len:
            recs.append(
                f"DFS path is {lengths['dfs'] - min_len} node(s) longer than optimal; "
                "prefer BFS or A* when path quality matters."
            )
        if "bfs" in found and "astar" in found and nodes["bfs"] > 0:
            ratio = nodes["astar"] / nodes["bfs"]
            recs.append(f"A* explored {ratio:.0%} of the nodes explored by BFS.")
        if "dfs" in found:
            recs.append("DFS needs the least memory for single-path searches.")
        return best, recs

    def evaluate_complexity(self, maze_matrix, start_point=None,
                            end_point=None) -> Dict[str, Any]:
        """Evaluate structural complexity of a maze.

        Score = 0.5*path_length + 0.3*branch_points + 0.2*dead_ends + 0.1*open_cells.
        Path-based terms grow with maze size, so larger mazes score higher.

        Returns:
            Dict with success, error, complexity_score, path_length, branch_points,
            dead_ends, difficulty_level, open_cells, start_point, end_point.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "start_point": None,
            "end_point": None,
        }
        try:
            maze = normalize_matrix(maze_matrix)
            rows, cols = maze.shape
            open_mask = maze == PATH
            open_cells = int(np.count_nonzero(open_mask))
            if open_cells == 0:
                raise ValueError("maze has no open cells to evaluate")

            padded = np.pad(open_mask.astype(np.int32), 1)
            degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                      + padded[1:-1, :-2] + padded[1:-1, 2:])
            dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))
            branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))

            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = normalize_point(start_point, rows, cols, "start_point")
            distances = bfs_distances(maze, start)

            if end_point is None:
                end = start
                best_dist = -1
                for node, dist in distances.items():
                    if dist >= best_dist:
                        end, best_dist = node, dist
            else:
                end = normalize_point(end_point, rows, cols, "end_point")

            path_length = distances[end] + 1 if end in distances else 0
            score = (0.5 * path_length + 0.3 * branch_points
                     + 0.2 * dead_ends + 0.1 * open_cells)
            result.update(
                success=True,
                complexity_score=round(float(score), 2),
                path_length=int(path_length),
                branch_points=branch_points,
                dead_ends=dead_ends,
                difficulty_level=self._difficulty(score),
                open_cells=open_cells,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
                rows=rows,
                cols=cols,
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        except Exception as exc:
            result["error"] = str(exc) or type(exc).__name__
        return result

    @staticmethod
    def _difficulty(score: float) -> str:
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return DIFFICULTY_TOP_LABEL
