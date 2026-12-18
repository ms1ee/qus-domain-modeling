"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import iter_neighbors, to_coordinate
from maze_validator import MazeValidator
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


def _stats(values: List[float]) -> Dict[str, float]:
    array = np.asarray(values, dtype=float)
    return {
        "mean": float(array.mean()),
        "min": float(array.min()),
        "max": float(array.max()),
        "std": float(array.std()),
    }


def _build_recommendations(
    time_stats: Dict[str, Dict[str, float]],
    explored: Dict[str, Dict[str, float]],
    lengths: Dict[str, Dict[str, Any]],
) -> List[str]:
    found = [name for name in time_stats if lengths[name]["found_solution"]]
    if not found:
        return ["No algorithm found a path between start and end; the maze may be disconnected."]

    recommendations: List[str] = []
    missing = [name for name in time_stats if name not in found]
    if missing:
        recommendations.append(
            "No path found by: " + ", ".join(name.upper() for name in missing) + "."
        )

    fastest = min(found, key=lambda name: time_stats[name]["mean"])
    recommendations.append(
        f"Fastest average search time: {fastest.upper()} "
        f"({time_stats[fastest]['mean']:.6f} s)."
    )
    fewest = min(found, key=lambda name: explored[name]["mean"])
    recommendations.append(
        f"Fewest explored nodes: {fewest.upper()} "
        f"({explored[fewest]['mean']:.1f} nodes)."
    )

    shortest = min(lengths[name]["path_length"] for name in found)
    optimal = [name for name in found if lengths[name]["path_length"] == shortest]
    recommendations.append(
        f"Shortest path length: {shortest} (found by "
        + ", ".join(name.upper() for name in optimal)
        + ")."
    )
    if "dfs" in found and lengths["dfs"]["path_length"] > shortest:
        recommendations.append(
            "DFS returns a valid but longer path; use BFS or A* when the shortest route matters."
        )
    if "bfs" in found and "astar" in found:
        if explored["astar"]["mean"] < explored["bfs"]["mean"]:
            recommendations.append(
                "A* explores fewer nodes than BFS while keeping optimality; "
                "prefer A* for large or complex mazes."
            )
        else:
            recommendations.append(
                "BFS is competitive on this maze; it is simple and guarantees the shortest path."
            )
    if fewest == "dfs":
        recommendations.append(
            "DFS is memory-efficient and suits single-path scenarios where optimality is not required."
        )
    return recommendations


class PerformanceAnalyzer:
    """Compares pathfinding algorithms over repeated runs on a maze."""

    def __init__(self, algorithms: Optional[List[str]] = None, iterations: int = 3, heuristic: str = "manhattan") -> None:
        self.algorithms = list(algorithms) if algorithms else list(SUPPORTED_ALGORITHMS)
        self.iterations = iterations
        self.heuristic = heuristic
        self.validator = MazeValidator()
        self.last_report: Optional[str] = None

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run each algorithm `iterations` times and build a comparison report.

        Returns a dict with keys: success, error, time_statistics,
        explored_node_comparison, path_length_comparison, recommendations, report.
        """
        def failure(message: str) -> Dict[str, Any]:
            return {
                "success": False,
                "error": message,
                "time_statistics": {},
                "explored_node_comparison": {},
                "path_length_comparison": {},
                "recommendations": [],
                "report": "",
            }

        names_input = list(algorithms) if algorithms is not None else list(self.algorithms)
        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
            return failure(f"iterations must be a positive integer, got {runs!r}")
        if not names_input:
            return failure("At least one algorithm must be specified")

        names: List[str] = []
        for algorithm in names_input:
            name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
            if name not in SUPPORTED_ALGORITHMS:
                return failure(f"Unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return failure("; ".join(validation["errors"]))

        maze = np.asarray(maze_matrix)
        finder = PathFinder(heuristic=self.heuristic)
        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, Dict[str, float]] = {}
        lengths: Dict[str, Dict[str, Any]] = {}

        for name in names:
            times: List[float] = []
            nodes: List[float] = []
            last = None
            for _ in range(runs):
                result = finder.solve(name, maze, start_point, end_point)
                if not result["success"]:
                    return failure(result["error"])
                times.append(result["search_time"])
                nodes.append(result["explored_nodes_count"])
                last = result
            time_stats[name] = {**_stats(times), "iterations": runs}
            explored[name] = _stats(nodes)
            lengths[name] = {
                "path_length": last["path_length"],
                "found_solution": last["found_solution"],
            }

        recommendations = _build_recommendations(time_stats, explored, lengths)
        report = self._format_report(time_stats, explored, lengths, recommendations)
        self.last_report = report
        return {
            "success": True,
            "error": None,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Evaluate maze complexity. See MazeComplexityEvaluator.evaluate."""
        return MazeComplexityEvaluator().evaluate(maze_matrix, start_point, end_point)

    @staticmethod
    def _format_report(time_stats, explored, lengths, recommendations) -> str:
        lines = ["Algorithm performance comparison", "=" * 32]
        lines.append(f"{'algorithm':<10}{'mean time (s)':>16}{'mean explored':>16}{'path length':>14}")
        for name in time_stats:
            lines.append(
                f"{name:<10}{time_stats[name]['mean']:>16.6f}"
                f"{explored[name]['mean']:>16.1f}{lengths[name]['path_length']:>14}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)


class MazeComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends.

    Score (0-100) = 100 * (0.5 * path_ratio + 0.25 * branch_ratio + 0.25 * dead_end_ratio),
    where each ratio is the corresponding count divided by the number of open cells
    and multiplied by 4 (capped at 1).

    Difficulty: <25 Easy, <50 Medium, <75 Hard, otherwise Very Hard.
    Mazes with no path from start to end are labelled Unsolvable.
    """

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        validator = MazeValidator()
        validation = validator.validate(maze_matrix, start_point, end_point, check_reachability=False)
        if not validation["valid"]:
            return {
                "success": False,
                "error": "; ".join(validation["errors"]),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "difficulty_level": "Invalid",
            }

        maze = np.asarray(maze_matrix)
        open_mask = maze == 0
        open_coords = np.argwhere(open_mask)
        open_cells = int(open_coords.shape[0])
        if open_cells == 0:
            return {
                "success": False,
                "error": "maze_matrix contains no open cells",
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "difficulty_level": "Invalid",
            }

        start = to_coordinate(start_point, "start_point") if start_point is not None else tuple(int(v) for v in open_coords[0])
        end = to_coordinate(end_point, "end_point") if end_point is not None else tuple(int(v) for v in open_coords[-1])

        branch_count = 0
        dead_end_count = 0
        for row, col in open_coords:
            degree = sum(1 for n in iter_neighbors(maze.shape, (int(row), int(col))) if open_mask[n])
            if degree == 1:
                dead_end_count += 1
            elif degree >= 3:
                branch_count += 1

        search = BFSSolver().solve(maze, start, end)
        path_length = int(search.path_length)

        path_ratio = min(1.0, path_length / open_cells * 4)
        branch_ratio = min(1.0, branch_count / open_cells * 4)
        dead_ratio = min(1.0, dead_end_count / open_cells * 4)
        score = round(100.0 * (0.5 * path_ratio + 0.25 * branch_ratio + 0.25 * dead_ratio), 2)

        if not search.found:
            difficulty = "Unsolvable"
        elif score < 25:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 75:
            difficulty = "Hard"
        else:
            difficulty = "Very Hard"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_point_count": int(branch_count),
            "dead_end_count": int(dead_end_count),
            "difficulty_level": difficulty,
            "open_cells": open_cells,
            "start_point": list(start),
            "end_point": list(end),
        }
