"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from common import OPEN, WALL, bfs_distances, open_neighbors, parse_point, validate_maze_matrix
from config import DEFAULT_CONFIG
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and evaluates maze complexity."""

    SUPPORTED = ("dfs", "bfs", "astar")

    def __init__(self, default_iterations: int = 3,
                 complexity_thresholds: Optional[Dict[str, float]] = None):
        self.iterations = default_iterations
        thresholds = complexity_thresholds or DEFAULT_CONFIG["complexity_thresholds"]
        self.thresholds = dict(thresholds)
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms: Optional[Sequence[str]] = None,
                           iterations: Optional[int] = None) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with keys: success, error, algorithms, iterations,
            time_statistics (mean/min/max/std seconds per algorithm),
            explored_node_comparison (mean explored nodes),
            path_length_comparison, found, recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = list(self.SUPPORTED)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        elif not isinstance(algorithms, (list, tuple)):
            return self._error_report("algorithms must be a list of algorithm names")
        if not algorithms:
            return self._error_report("no algorithms specified")

        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
            return self._error_report(f"iterations must be a positive integer, got {iterations!r}")
        runs = int(runs)

        try:
            maze = validate_maze_matrix(maze_matrix)
            start = parse_point(start_point, maze.shape, "start point")
            end = parse_point(end_point, maze.shape, "end point")
            if maze[start] == WALL or maze[end] == WALL:
                raise ValueError("start and end points must be open cells")
        except ValueError as exc:
            return self._error_report(str(exc))

        keys: List[str] = []
        for algo in algorithms:
            key = str(algo).lower().strip()
            if key not in self.SUPPORTED:
                return self._error_report(f"unsupported algorithm {algo!r}")
            keys.append(key)

        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, float] = {}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}

        for key in keys:
            times: List[float] = []
            counts: List[int] = []
            found_all = True
            length = 0
            for _ in range(runs):
                res = self.path_finder.solve(key, maze, start, end)
                if res["error"]:
                    return self._error_report(res["error"])
                times.append(res["search_time"])
                counts.append(res["explored_nodes_count"])
                found_all = found_all and res["found_solution"]
                length = res["path_length"]
            time_stats[key] = {
                "mean": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "std": statistics.pstdev(times) if len(times) > 1 else 0.0,
            }
            explored[key] = float(statistics.mean(counts))
            lengths[key] = int(length)
            found[key] = bool(found_all)

        return {
            "success": True,
            "error": None,
            "algorithms": keys,
            "iterations": runs,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found": found,
            "recommendations": self._recommend(keys, time_stats, explored, lengths, found),
        }

    def _recommend(self, keys, time_stats, explored, lengths, found) -> List[str]:
        """Build textual algorithm recommendations from the measurements."""
        found_keys = [k for k in keys if found[k]]
        if not found_keys:
            return ["No algorithm found a path; verify that the start and end points are connected."]

        recs: List[str] = []
        best_len = min(lengths[k] for k in found_keys)
        optimal = [k for k in found_keys if lengths[k] == best_len]
        best = min(optimal, key=lambda k: (explored[k], time_stats[k]["mean"]))
        recs.append(
            f"Recommended: {best.upper()} - finds a shortest path of length {best_len} "
            f"while exploring the fewest nodes ({explored[best]:.1f} on average) "
            "among optimal solvers."
        )
        fastest = min(found_keys, key=lambda k: time_stats[k]["mean"])
        recs.append(
            f"Fastest measured search: {fastest.upper()} "
            f"({time_stats[fastest]['mean'] * 1000:.3f} ms on average)."
        )
        for key in found_keys:
            if lengths[key] > best_len:
                recs.append(
                    f"{key.upper()} path is {lengths[key] - best_len} steps longer than optimal; "
                    "use it when any feasible path is enough and memory is limited."
                )
        if "astar" in found_keys and "bfs" in found_keys and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
        for key in keys:
            if not found[key]:
                recs.append(f"{key.upper()} failed to find a path in at least one run.")
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Assess the structural complexity of a maze.

        If start/end are omitted, start is the first open cell in row-major
        order and end is the open cell farthest from it.

        Returns:
            dict with keys: complexity_score, branch_points, dead_ends,
            path_length, open_cells, difficulty_level, start_point, end_point, error.
        """
        try:
            maze = validate_maze_matrix(maze_matrix)
            open_cells = np.argwhere(maze == OPEN)
            if open_cells.size == 0:
                raise ValueError("maze contains no open cells")
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_point(start_point, maze.shape, "start point")
            if maze[start] == WALL:
                raise ValueError("start point must be an open cell")
            if end_point is None:
                dist = bfs_distances(maze, start)
                e_row, e_col = np.unravel_index(int(np.argmax(dist)), dist.shape)
                end = (int(e_row), int(e_col))
            else:
                end = parse_point(end_point, maze.shape, "end point")
            if maze[end] == WALL:
                raise ValueError("end point must be an open cell")
        except ValueError as exc:
            return self._complexity_error(str(exc))

        path_result = self.path_finder.solve("bfs", maze, list(start), list(end))
        path_length = int(path_result["path_length"]) if path_result["found_solution"] else 0

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = sum(1 for _ in open_neighbors(maze, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        score = round(0.4 * path_length + 0.3 * branch_points + 0.3 * dead_ends, 2)
        easy_max = float(self.thresholds.get("easy", 30.0))
        medium_max = float(self.thresholds.get("medium", 80.0))
        if score <= easy_max:
            difficulty = "easy"
        elif score <= medium_max:
            difficulty = "medium"
        else:
            difficulty = "hard"

        return {
            "complexity_score": float(score),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "path_length": path_length,
            "open_cells": int(len(open_cells)),
            "difficulty_level": difficulty,
            "start_point": list(start),
            "end_point": list(end),
            "error": None,
        }

    @staticmethod
    def _error_report(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found": {},
            "recommendations": [],
        }

    @staticmethod
    def _complexity_error(message: str) -> Dict[str, Any]:
        return {
            "complexity_score": 0.0,
            "branch_points": 0,
            "dead_ends": 0,
            "path_length": 0,
            "open_cells": 0,
            "difficulty_level": None,
            "start_point": None,
            "end_point": None,
            "error": message,
        }
