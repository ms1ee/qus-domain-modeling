"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import numbers
from typing import Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_in_bounds, parse_point, prepare_search_inputs, to_maze_array
from config import (
    ASTAR_RECOMMENDATION_RATIO,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    DIFFICULTY_TOP_LABEL,
    OPEN_VALUE,
    SUPPORTED_SOLVERS,
    normalize_algorithm_name,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity.

    Attributes:
        iterations: default number of repeated runs per algorithm.
    """

    def __init__(self, iterations: int = DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.pathfinder = PathFinder()

    # ------------------------------------------------------------------ #
    # Algorithm comparison
    # ------------------------------------------------------------------ #
    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> dict:
        """Run the given algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: 2D matrix of 0/1 values.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.
            algorithms: list of "dfs", "bfs", "astar" (or "A*"); defaults to all.
            iterations: number of runs per algorithm; defaults to self.iterations.

        Returns:
            dict with success, error, algorithms, iterations, time_statistics
            (mean/min/max seconds per algorithm), explored_node_counts (mean),
            path_lengths, found_solution, recommendations (list[str]) and report (str).
        """
        try:
            algo_names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithms": [],
                "iterations": 0,
                "time_statistics": {},
                "explored_node_counts": {},
                "path_lengths": {},
                "found_solution": {},
                "recommendations": [],
                "report": "",
            }

        time_stats: Dict[str, dict] = {}
        explored: Dict[str, float] = {}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}
        times_raw: Dict[str, float] = {}
        errors: Dict[str, str] = {}

        for name in algo_names:
            times: List[float] = []
            explored_counts: List[int] = []
            first_length: Optional[int] = None
            first_found = False
            for run_index in range(runs):
                res = self.pathfinder.solve(name, maze, start, end)
                if res["error"]:
                    errors[name] = res["error"]
                    break
                times.append(res["search_time"])
                explored_counts.append(res["explored_nodes_count"])
                if run_index == 0:
                    first_length = res["path_length"]
                    first_found = res["found_solution"]
            if not times:
                continue
            time_stats[name] = {
                "mean": float(np.mean(times)),
                "min": float(np.min(times)),
                "max": float(np.max(times)),
                "runs": len(times),
            }
            times_raw[name] = time_stats[name]["mean"]
            explored[name] = float(np.mean(explored_counts))
            lengths[name] = int(first_length or 0)
            found[name] = bool(first_found)

        completed = [n for n in algo_names if n in time_stats]
        recommendations = self._build_recommendations(completed, found, lengths, explored, times_raw)
        for name, message in errors.items():
            recommendations.append(f"{name.upper()} could not be evaluated: {message}")

        report = self._format_report(runs, completed, time_stats, explored, lengths, found)
        return {
            "success": len(completed) > 0,
            "error": None if completed else "no algorithm could be evaluated",
            "algorithms": completed,
            "iterations": runs,
            "time_statistics": time_stats,
            "explored_node_counts": explored,
            "path_lengths": lengths,
            "found_solution": found,
            "recommendations": recommendations,
            "report": report,
        }

    def _normalize_algorithms(self, algorithms) -> List[str]:
        if algorithms is None:
            return list(SUPPORTED_SOLVERS)
        if isinstance(algorithms, str) or not hasattr(algorithms, "__iter__"):
            raise TypeError("algorithms must be a list of algorithm names")
        names: List[str] = []
        for item in algorithms:
            key = normalize_algorithm_name(item)
            if key not in SUPPORTED_SOLVERS:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from {list(SUPPORTED_SOLVERS)}"
                )
            if key not in names:
                names.append(key)
        if not names:
            raise ValueError("algorithms must contain at least one algorithm name")
        return names

    def _normalize_iterations(self, iterations) -> int:
        value = self.iterations if iterations is None else iterations
        if isinstance(value, bool) or not isinstance(value, numbers.Integral) or value < 1:
            raise ValueError("iterations must be a positive integer")
        return int(value)

    @staticmethod
    def _build_recommendations(names, found, lengths, explored, times) -> List[str]:
        solved = [n for n in names if found.get(n)]
        if not solved:
            return ["No algorithm found a path; verify that start and end points are connected."]
        recs: List[str] = []
        best_len = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == best_len]
        recs.append(
            f"For the shortest path use {' or '.join(n.upper() for n in optimal)} "
            f"(path length {best_len})."
        )
        fastest = min(solved, key=lambda n: times[n])
        recs.append(f"Fastest average search time: {fastest.upper()}.")
        least = min(solved, key=lambda n: explored[n])
        recs.append(f"Fewest nodes explored: {least.upper()}.")
        if "astar" in solved and "bfs" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= ASTAR_RECOMMENDATION_RATIO:
                recs.append(
                    f"A* explored {100 * (1 - ratio):.1f}% fewer nodes than BFS while keeping "
                    "the optimal length; prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    "A* showed little exploration savings on this maze; BFS is adequate here."
                )
        if "dfs" in solved and lengths["dfs"] > best_len:
            recs.append(
                f"DFS path is {lengths['dfs'] - best_len} steps longer than optimal; "
                "use BFS or A* when path quality matters."
            )
        if "dfs" in solved and "bfs" in solved:
            recs.append("DFS uses little memory and suits single-path exploration.")
        return recs

    @staticmethod
    def _format_report(runs, names, time_stats, explored, lengths, found) -> str:
        lines = ["Algorithm performance comparison", f"Iterations per algorithm: {runs}"]
        lines.append(
            f"{'Algorithm':<10}{'Mean time (ms)':>16}{'Explored nodes':>16}{'Path length':>13}{'Found':>8}"
        )
        for name in names:
            stats = time_stats[name]
            lines.append(
                f"{name.upper():<10}{stats['mean'] * 1000:>16.3f}{explored[name]:>16.1f}"
                f"{lengths[name]:>13d}{str(found[name]):>8}"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Complexity evaluation
    # ------------------------------------------------------------------ #
    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Evaluate maze complexity.

        If start/end are not given, the first and last open cells in row-major
        order are used. The path length is the shortest path found by BFS.

        Returns:
            dict with success, error, complexity_score (0-100), path_length,
            branch_points (open cells with >= 3 open neighbours), dead_ends
            (open cells with exactly 1 open neighbour), difficulty_level,
            open_cells, connected, start_point, end_point.
        """
        failure = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "connected": False,
            "start_point": None,
            "end_point": None,
        }
        try:
            maze = to_maze_array(maze_matrix)
            open_positions = np.argwhere(maze == OPEN_VALUE)
            if len(open_positions) == 0:
                raise ValueError("maze has no open cells")
            if start_point is None:
                start = (int(open_positions[0][0]), int(open_positions[0][1]))
            else:
                start = parse_point(start_point, "start_point")
            if end_point is None:
                end = (int(open_positions[-1][0]), int(open_positions[-1][1]))
            else:
                end = parse_point(end_point, "end_point")
            check_in_bounds(maze.shape, start, "start_point")
            check_in_bounds(maze.shape, end, "end_point")
            if maze[start] != OPEN_VALUE or maze[end] != OPEN_VALUE:
                raise ValueError("start_point and end_point must lie on open cells")
        except (TypeError, ValueError) as exc:
            failure["error"] = str(exc)
            return failure

        open_count = len(open_positions)
        path_result = BFSSolver().solve(maze, start, end)
        path_length = int(path_result.path_length)

        open_mask = (maze == OPEN_VALUE).astype(np.int32)
        neighbor_counts = np.zeros(maze.shape, dtype=np.int32)
        neighbor_counts[1:, :] += open_mask[:-1, :]
        neighbor_counts[:-1, :] += open_mask[1:, :]
        neighbor_counts[:, 1:] += open_mask[:, :-1]
        neighbor_counts[:, :-1] += open_mask[:, 1:]
        neighbor_counts = neighbor_counts * open_mask

        branch_points = int(np.count_nonzero(neighbor_counts >= 3))
        dead_ends = int(np.count_nonzero(neighbor_counts == 1))

        path_ratio = path_length / open_count
        branch_density = branch_points / open_count
        dead_end_density = dead_ends / open_count
        score = 100.0 * (
            0.4 * min(1.0, path_ratio * 5.0)
            + 0.3 * min(1.0, branch_density * 4.0)
            + 0.3 * min(1.0, dead_end_density * 4.0)
        )
        score = round(float(score), 2)

        difficulty = DIFFICULTY_TOP_LABEL
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": open_count,
            "connected": bool(path_result.found),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }
