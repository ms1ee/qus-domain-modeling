"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from algorithms.common import open_neighbors, prepare_search_inputs
from config import DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, PATH, SUPPORTED_SOLVERS
from maze_validator import coerce_maze
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and scores maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder or PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Sequence[str],
        iterations: int = DEFAULT_ITERATIONS,
    ) -> Dict[str, Any]:
        """Run each algorithm repeatedly and compare the results.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.
            algorithms: Names from {"dfs", "bfs", "astar"}.
            iterations: Number of timed runs per algorithm (positive integer).

        Returns:
            Dictionary with success, error, per-algorithm statistics under
            "algorithms", the comparisons "time_comparison", "explored_comparison",
            "path_length_comparison", a text "report", and the list
            "recommendations" of suggestion strings.
        """
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error("iterations must be a positive integer")
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return self._error("algorithms must be a non-empty list of algorithm names")

        names: List[str] = []
        for algo in algorithms:
            key = algo.strip().lower() if isinstance(algo, str) else ""
            if key not in SUPPORTED_SOLVERS:
                return self._error(
                    f"unsupported algorithm {algo!r}; expected one of {', '.join(SUPPORTED_SOLVERS)}"
                )
            if key not in names:
                names.append(key)

        try:
            prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        stats: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times: List[float] = []
            explored: List[int] = []
            lengths: List[int] = []
            found_flags: List[bool] = []
            failure = None
            for _ in range(int(iterations)):
                result = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if result.get("error"):
                    failure = result["error"]
                    break
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                lengths.append(result["path_length"])
                found_flags.append(result["found_solution"])
            if failure is not None:
                stats[name] = {"algorithm": name, "success": False, "error": failure}
                continue
            stats[name] = {
                "algorithm": name,
                "success": True,
                "error": None,
                "found_solution": all(found_flags),
                "iterations": int(iterations),
                "mean_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "mean_explored_nodes": float(np.mean(explored)),
                "path_length": int(lengths[-1]),
            }

        successful = {n: s for n, s in stats.items() if s["success"]}
        time_comparison = {n: s["mean_time"] for n, s in successful.items()}
        explored_comparison = {n: s["mean_explored_nodes"] for n, s in successful.items()}
        path_length_comparison = {n: s["path_length"] for n, s in successful.items()}
        recommendations = self._recommend(successful)
        report = self._format_report(stats, int(iterations), recommendations)

        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "algorithms": stats,
            "time_comparison": time_comparison,
            "explored_comparison": explored_comparison,
            "path_length_comparison": path_length_comparison,
            "report": report,
            "recommendations": recommendations,
        }

    def evaluate_complexity(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Score the complexity of a maze.

        The score (0-100) is a weighted sum of three normalised terms:
          50%: solution path length relative to the number of open cells,
          25%: branch-point density (open cells with 3+ open neighbours),
          25%: dead-end density (open cells with exactly one open neighbour).

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: Optional start; defaults to the first open cell.
            end_point: Optional end; defaults to the last open cell.

        Returns:
            Dictionary with success, error, complexity_score, difficulty_level,
            and statistics (path_length, branch_points, dead_ends, open_cells,
            total_cells, open_ratio, start_point, end_point).
        """
        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        open_positions = np.argwhere(grid == PATH)
        if open_positions.size == 0:
            return self._error("maze has no open cells")
        if start_point is None:
            start_point = [int(v) for v in open_positions[0]]
        if end_point is None:
            end_point = [int(v) for v in open_positions[-1]]

        try:
            open_grid, start, end = prepare_search_inputs(grid, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        solution = self.path_finder.solve("bfs", grid, list(start), list(end))
        path_length = int(solution["path_length"]) if solution["found_solution"] else 0

        rows, cols = grid.shape
        open_count = 0
        branch_points = 0
        dead_ends = 0
        for r in range(rows):
            for c in range(cols):
                if not open_grid[r][c]:
                    continue
                open_count += 1
                degree = len(open_neighbors(open_grid, (r, c)))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

        length_term = min(1.0, path_length / max(1, open_count) * 3.0)
        branch_term = min(1.0, branch_points / max(1, open_count) * 5.0)
        dead_term = min(1.0, dead_ends / max(1, open_count) * 5.0)
        score = round(100.0 * (0.5 * length_term + 0.25 * branch_term + 0.25 * dead_term), 2)

        difficulty = DIFFICULTY_LEVELS[-1][1]
        for upper, label in DIFFICULTY_LEVELS:
            if score < upper:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "total_cells": int(rows * cols),
                "open_ratio": float(open_count / (rows * cols)),
                "start_point": list(start),
                "end_point": list(end),
            },
        }

    @staticmethod
    def _recommend(successful: Dict[str, Dict[str, Any]]) -> List[str]:
        recommendations: List[str] = []
        found = {n: s for n, s in successful.items() if s["found_solution"]}
        if not found:
            recommendations.append(
                "No algorithm found a path; verify that the start and end points are connected."
            )
            return recommendations

        fastest = min(found, key=lambda n: found[n]["mean_time"])
        recommendations.append(
            f"Fastest on this maze: {fastest} (mean {found[fastest]['mean_time']:.6f} s)."
        )

        if "bfs" in found and "astar" in found and found["bfs"]["mean_explored_nodes"] > 0:
            ratio = found["astar"]["mean_explored_nodes"] / found["bfs"]["mean_explored_nodes"]
            recommendations.append(
                f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS; "
                "prefer A* for large or complex mazes."
            )

        optimal = min(s["path_length"] for s in found.values())
        for name, stat in found.items():
            if stat["path_length"] > optimal:
                extra = (stat["path_length"] - optimal) / optimal * 100.0
                recommendations.append(
                    f"{name} returned a path of length {stat['path_length']}, {extra:.1f}% longer "
                    f"than the optimal {optimal}; use BFS or A* when the shortest path matters."
                )

        optimal_candidates = {n: s for n, s in found.items() if s["path_length"] == optimal}
        choice = min(optimal_candidates, key=lambda n: optimal_candidates[n]["mean_explored_nodes"])
        recommendations.append(
            f"Recommended algorithm for this maze: {choice} (optimal path length {optimal}, "
            f"mean {optimal_candidates[choice]['mean_explored_nodes']:.1f} explored nodes)."
        )
        return recommendations

    @staticmethod
    def _format_report(
        stats: Dict[str, Dict[str, Any]],
        iterations: int,
        recommendations: List[str],
    ) -> str:
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))", ""]
        header = f"{'algorithm':<10}{'mean_time(s)':>16}{'explored(avg)':>16}{'path_length':>14}{'found':>8}"
        lines.append(header)
        lines.append("-" * len(header))
        for name, stat in stats.items():
            if not stat["success"]:
                lines.append(f"{name:<10}  error: {stat['error']}")
                continue
            lines.append(
                f"{name:<10}{stat['mean_time']:>16.6f}{stat['mean_explored_nodes']:>16.1f}"
                f"{stat['path_length']:>14d}{str(stat['found_solution']):>8}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "algorithms": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "report": "",
            "recommendations": [],
        }
