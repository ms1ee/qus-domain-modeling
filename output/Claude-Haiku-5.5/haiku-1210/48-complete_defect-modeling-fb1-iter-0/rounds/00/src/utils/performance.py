"""Performance comparison of pathfinding algorithms and maze complexity scoring."""

from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms._common import bfs_distances
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks solvers and evaluates maze complexity."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, iterations: int = 3) -> None:
        self.name = "PerformanceAnalyzer"
        self.iterations = iterations
        self._finder = PathFinder()
        self._validator = MazeValidator()

    @staticmethod
    def _best(values: Dict[str, Any]) -> str:
        return min(values, key=lambda key: values[key])

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Compare pathfinding algorithms on one maze.

        Args:
            maze_matrix: Maze matrix of 0/1 values.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: Algorithm names (subset of dfs, bfs, astar). Defaults to all.
            iterations: Number of timed runs per algorithm.

        Returns:
            Dict with keys: success, error, time_statistics (per algorithm mean,
            min, max, std in seconds), explored_node_comparison and
            path_length_comparison (each with "values" and "best"), and
            recommendations (list[str]).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }
        try:
            runs = self.iterations if iterations is None else iterations
            if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
                raise ValueError("iterations must be a positive integer")
            requested = list(self.SUPPORTED_ALGORITHMS if algorithms is None else algorithms)
            names: List[str] = []
            for algo in requested:
                if not isinstance(algo, str) or algo.strip().lower() not in self.SUPPORTED_ALGORITHMS:
                    raise ValueError(f"unsupported algorithm '{algo}'; choose from dfs, bfs, astar")
                key = algo.strip().lower()
                if key not in names:
                    names.append(key)
            if len(names) < 2:
                raise ValueError("at least two distinct algorithms are required for comparison")

            errors = self._validator.validate(maze_matrix, start_point, end_point)["error_messages"]
            if errors:
                raise ValueError("; ".join(errors))

            measured: Dict[str, Dict[str, Any]] = {}
            for key in names:
                times: List[float] = []
                last: Optional[Dict[str, Any]] = None
                for _ in range(runs):
                    last = self._finder.solve(key, maze_matrix, start_point, end_point)
                    if not last["success"]:
                        raise ValueError(last["error"])
                    times.append(last["search_time"])
                if not last["found_solution"]:
                    raise ValueError(f"{key} could not find a path between start and end points")
                measured[key] = {
                    "times": times,
                    "explored": last["explored_nodes_count"],
                    "path_length": last["path_length"],
                }

            mean_times: Dict[str, float] = {}
            for key in names:
                times = measured[key]["times"]
                mean_times[key] = statistics.mean(times)
                report["time_statistics"][key] = {
                    "mean_s": mean_times[key],
                    "min_s": min(times),
                    "max_s": max(times),
                    "std_s": statistics.pstdev(times) if len(times) > 1 else 0.0,
                    "iterations": runs,
                }

            explored = {key: measured[key]["explored"] for key in names}
            lengths = {key: measured[key]["path_length"] for key in names}
            report["explored_node_comparison"] = {"values": explored, "best": self._best(explored)}
            report["path_length_comparison"] = {"values": lengths, "best": self._best(lengths)}
            report["recommendations"] = self._recommend(names, mean_times, explored, lengths)
            report["success"] = True
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:  # defensive
            report["error"] = f"unexpected comparison failure: {exc}"
        return report

    def _recommend(
        self,
        names: List[str],
        mean_times: Dict[str, float],
        explored: Dict[str, int],
        lengths: Dict[str, int],
    ) -> List[str]:
        recs: List[str] = []
        fastest = self._best(mean_times)
        recs.append(f"Fastest average search time: {fastest} ({mean_times[fastest] * 1000:.3f} ms).")

        shortest = min(lengths.values())
        optimal = sorted(key for key in names if lengths[key] == shortest)
        if len(set(lengths.values())) > 1:
            recs.append(
                f"Path lengths differ. Shortest path ({shortest} cells) found by: {', '.join(optimal)}. "
                "Use bfs or astar when optimality matters."
            )
        else:
            recs.append(f"All algorithms found paths of equal length ({shortest} cells).")

        if "astar" in explored and "bfs" in explored and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"] * 100.0
            recs.append(f"A* explored {ratio:.1f}% of the nodes explored by BFS.")
        if "dfs" in names:
            recs.append("DFS uses the least memory but does not guarantee the shortest path.")

        fewest = self._best(explored)
        recs.append(f"Fewest nodes explored: {fewest} ({explored[fewest]}).")

        if "astar" in optimal:
            recs.append("Recommendation: astar for complex mazes where optimal paths and efficiency both matter.")
        elif "bfs" in optimal:
            recs.append("Recommendation: bfs for guaranteed shortest paths on small or multi-path mazes.")
        else:
            recs.append("Recommendation: dfs when any path is sufficient and memory is constrained.")
        return recs

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Score maze complexity from path length, branch points and dead ends.

        The score (0-100) combines branch-point density (40%), dead-end density
        (30%) and the path-length ratio relative to open cells (30%).

        Returns:
            Dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, open_cells, difficulty_level.
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty_level": None,
        }
        try:
            errors = self._validator.check_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            grid = np.asarray(maze_matrix)
            open_mask = grid == 0
            open_count = int(np.count_nonzero(open_mask))
            if open_count == 0:
                raise ValueError("maze has no open cells")

            start = tuple(int(x) for x in np.argwhere(open_mask)[0])
            dist = bfs_distances(open_mask, start)
            masked = np.where(dist >= 0, dist, -1)
            idx = np.unravel_index(int(np.argmax(masked)), dist.shape)
            path_length = int(dist[idx]) + 1

            padded = np.pad(open_mask.astype(np.int64), 1)
            neighbour_counts = (
                padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
            )
            branch_points = int(np.count_nonzero(open_mask & (neighbour_counts >= 3)))
            dead_ends = int(np.count_nonzero(open_mask & (neighbour_counts == 1)))

            branch_ratio = branch_points / open_count
            dead_ratio = dead_ends / open_count
            path_ratio = path_length / open_count
            score = 100.0 * (
                0.4 * min(1.0, branch_ratio / 0.25)
                + 0.3 * min(1.0, dead_ratio / 0.10)
                + 0.3 * min(1.0, path_ratio / 0.50)
            )
            score = round(score, 2)
            if score < 30:
                level = "Easy"
            elif score < 55:
                level = "Medium"
            elif score < 75:
                level = "Hard"
            else:
                level = "Expert"

            report.update(
                success=True,
                complexity_score=score,
                path_length=path_length,
                branch_points=branch_points,
                dead_ends=dead_ends,
                open_cells=open_count,
                difficulty_level=level,
            )
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:  # defensive
            report["error"] = f"unexpected complexity failure: {exc}"
        return report
