"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

import config
from algorithms.base import neighbors, prepare_maze, prepare_search
from algorithms.bfs_solver import BFSSolver
from config import PATH
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares search algorithms and scores maze complexity.

    Attributes:
        iterations: Default number of timed iterations per algorithm.
    """

    def __init__(self, iterations: int = config.DEFAULT_ITERATIONS) -> None:
        self.iterations = iterations

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run each algorithm repeatedly and build a comparison report.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: Start coordinate [row, column].
            end_point: End coordinate [row, column].
            algorithms: Algorithms to compare ("dfs", "bfs", "astar"; aliases
                such as "A*" accepted); defaults to all.
            iterations: Number of timed runs per algorithm (positive int).

        Returns:
            Dictionary with success, error, time_statistics (mean/min/max seconds),
            explored_node_counts, path_length_comparison, found_solution,
            recommended_algorithm and recommendations (list of str).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_counts": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }
        try:
            iters = self._validate_iterations(iterations if iterations is not None else self.iterations)
            algs = self._normalize_algorithms(algorithms)
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        finder = PathFinder()
        for alg in algs:
            times: List[float] = []
            last: Optional[Dict[str, Any]] = None
            for _ in range(iters):
                outcome = finder.solve(alg, grid, start, end)
                if outcome["error"]:
                    report["error"] = outcome["error"]
                    return report
                times.append(outcome["search_time"])
                last = outcome
            report["time_statistics"][alg] = {
                "mean": sum(times) / len(times),
                "min": min(times),
                "max": max(times),
            }
            report["explored_node_counts"][alg] = last["explored_nodes_count"]
            report["path_length_comparison"][alg] = last["path_length"]
            report["found_solution"][alg] = last["found_solution"]

        report["algorithms"] = algs
        report["iterations"] = iters
        report["recommended_algorithm"] = self._recommend(report, algs)
        report["recommendations"] = self._build_recommendations(report, algs)
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Compute structural statistics and a complexity score for a maze.

        Start and end are the first and last open cells in row-major order.
        Score = 0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends.

        Returns:
            Dictionary with success, error, complexity_score, path_length,
            branch_point_count, dead_end_count, open_cell_count, start_point,
            end_point and difficulty_level.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "start_point": None,
            "end_point": None,
            "difficulty_level": None,
        }
        try:
            grid = prepare_maze(maze_matrix)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        open_nodes = np.argwhere(grid == PATH)
        if open_nodes.size == 0:
            result["error"] = "maze has no open (path) cells"
            return result

        start = (int(open_nodes[0][0]), int(open_nodes[0][1]))
        end = (int(open_nodes[-1][0]), int(open_nodes[-1][1]))
        branch = 0
        dead = 0
        for r, c in open_nodes:
            degree = len(neighbors(grid, (int(r), int(c))))
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        path_length = BFSSolver().solve(grid, start, end).path_length
        weights = config.COMPLEXITY_WEIGHTS
        score = (
            weights["path_length"] * path_length
            + weights["branch_points"] * branch
            + weights["dead_ends"] * dead
        )
        score = round(float(score), 2)

        difficulty = "expert"
        for bound, label in config.COMPLEXITY_DIFFICULTY_THRESHOLDS:
            if score < bound:
                difficulty = label
                break

        result.update(
            {
                "success": True,
                "complexity_score": score,
                "path_length": path_length,
                "branch_point_count": branch,
                "dead_end_count": dead,
                "open_cell_count": int(open_nodes.shape[0]),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "difficulty_level": difficulty,
            }
        )
        return result

    @staticmethod
    def _validate_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError("iterations must be an integer")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return int(iterations)

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if algorithms is None:
            return list(config.VALID_SOLVER_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        normalized: List[str] = []
        for alg in algorithms:
            name = PathFinder.normalize_algorithm(alg)
            if name is None:
                raise ValueError(
                    f"unknown algorithm {alg!r}; expected one of {list(config.VALID_SOLVER_ALGORITHMS)}"
                )
            if name not in normalized:
                normalized.append(name)
        return normalized

    @staticmethod
    def _recommend(report: Dict[str, Any], algs: List[str]) -> Optional[str]:
        candidates = [a for a in algs if report["found_solution"][a]]
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda a: (
                report["path_length_comparison"][a],
                report["explored_node_counts"][a],
                report["time_statistics"][a]["mean"],
            ),
        )

    @staticmethod
    def _build_recommendations(report: Dict[str, Any], algs: List[str]) -> List[str]:
        found = [a for a in algs if report["found_solution"][a]]
        if not found:
            return ["No algorithm found a path; verify the maze is connected and the endpoints are open."]

        messages: List[str] = []
        best = report["recommended_algorithm"]
        best_len = report["path_length_comparison"][best]
        messages.append(
            f"Recommended: {best} - shortest path length {best_len} with "
            f"{report['explored_node_counts'][best]} explored nodes "
            f"(mean {report['time_statistics'][best]['mean']:.6f}s)."
        )
        if "astar" in found and "bfs" in found and report["explored_node_counts"]["bfs"] > 0:
            ratio = report["explored_node_counts"]["astar"] / report["explored_node_counts"]["bfs"]
            messages.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
        if "dfs" in found and report["path_length_comparison"]["dfs"] > best_len:
            extra = report["path_length_comparison"]["dfs"] - best_len
            messages.append(
                f"DFS path is {extra} nodes longer than the optimal path; "
                "use BFS or A* when the shortest path matters."
            )
        messages.append(
            "For large or complex mazes A* is generally preferred; "
            "for small mazes BFS is simple and fast."
        )
        return messages
