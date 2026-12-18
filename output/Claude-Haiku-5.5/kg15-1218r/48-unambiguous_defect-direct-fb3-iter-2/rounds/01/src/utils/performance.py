"""Performance analysis: algorithm comparison and maze complexity evaluation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from config import (
    COMPLEXITY_DIFFICULTY_LEVELS,
    EXPERT_DIFFICULTY_LABEL,
    PATH,
    SOLVER_ALGORITHMS,
    normalize_algorithm_name,
)
from path_finder import PathFinder
from utils.grid import (
    bfs_distances,
    coerce_maze,
    count_components,
    open_neighbors,
    prepare_search,
)


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder or PathFinder()

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Any, iterations: Any) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2-D maze.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: positive integer number of timed runs per algorithm.

        Returns:
            dict with keys: success, error, results (per-algorithm statistics),
            comparison (fastest / fewest_explored / shortest_path names),
            recommendations (list[str]), report (text).
        """
        output: Dict[str, Any] = {
            "success": False,
            "error": None,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "report": "",
        }
        try:
            if (isinstance(iterations, (bool, np.bool_))
                    or not isinstance(iterations, (int, np.integer))
                    or iterations < 1):
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}")
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) \
                    or not algorithms:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names: List[str] = []
            for algorithm in algorithms:
                canonical = normalize_algorithm_name(algorithm, SOLVER_ALGORITHMS)
                if canonical not in names:
                    names.append(canonical)

            maze, start, end = prepare_search(maze_matrix, start_point, end_point)

            results: Dict[str, Dict[str, Any]] = {}
            for name in names:
                times: List[float] = []
                last: Dict[str, Any] = {}
                for _ in range(int(iterations)):
                    run = self.path_finder.solve(name, maze, start, end)
                    if run["error"]:
                        raise ValueError(f"{name} failed: {run['error']}")
                    times.append(float(run["search_time"]))
                    last = run
                results[name] = {
                    "found_solution": bool(last["found_solution"]),
                    "average_time": float(np.mean(times)),
                    "min_time": float(np.min(times)),
                    "max_time": float(np.max(times)),
                    "std_time": float(np.std(times)),
                    "explored_nodes_count": int(last["explored_nodes_count"]),
                    "path_length": int(last["path_length"]),
                    "iterations": int(iterations),
                }

            comparison, recommendations = _build_recommendations(results)
            output.update(
                success=True,
                results=results,
                comparison=comparison,
                recommendations=recommendations,
                report=_format_report(maze.shape, start, end, results, recommendations),
            )
        except (TypeError, ValueError) as exc:
            output["error"] = str(exc)
        except Exception as exc:
            output["error"] = f"unexpected error during comparison: {exc}"
        return output

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate structural complexity of a maze.

        The start is the first open cell; the end is the open cell farthest from
        it (double sweep). Branch points have >= 3 open neighbours; dead ends
        have exactly 1. The complexity score is
        path_length + 0.5 * branch_points + 0.5 * dead_ends + 0.02 * open_cells.

        Returns:
            dict with keys: success, error, complexity_score (float),
            difficulty (str), statistics (dict with path_length, branch_points,
            dead_ends, open_cells, wall_cells, open_ratio, rows, cols, start_point,
            end_point, components).
        """
        output: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        try:
            maze, err = coerce_maze(maze_matrix)
            if err is not None:
                raise ValueError(err)
            open_positions = np.argwhere(maze == PATH)
            if len(open_positions) == 0:
                raise ValueError("maze contains no open cells")

            first = (int(open_positions[0][0]), int(open_positions[0][1]))
            sweep_one = bfs_distances(maze, first)
            far = max(sweep_one.items(), key=lambda kv: (kv[1], kv[0]))[0]
            sweep_two = bfs_distances(maze, far)
            end = max(sweep_two.items(), key=lambda kv: (kv[1], kv[0]))[0]
            path_length = int(sweep_two[end])

            branch_points = 0
            dead_ends = 0
            for row, col in open_positions:
                degree = len(open_neighbors(maze, (int(row), int(col))))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            open_cells = int(len(open_positions))
            wall_cells = int(maze.size - open_cells)
            score = round(
                path_length + 0.5 * branch_points + 0.5 * dead_ends + 0.02 * open_cells, 2
            )
            difficulty = EXPERT_DIFFICULTY_LABEL
            for threshold, label in COMPLEXITY_DIFFICULTY_LEVELS:
                if score < threshold:
                    difficulty = label
                    break

            output.update(
                success=True,
                complexity_score=float(score),
                difficulty=difficulty,
                statistics={
                    "rows": int(maze.shape[0]),
                    "cols": int(maze.shape[1]),
                    "open_cells": open_cells,
                    "wall_cells": wall_cells,
                    "open_ratio": round(open_cells / maze.size, 4),
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "start_point": [first[0], first[1]],
                    "end_point": [int(end[0]), int(end[1])],
                    "components": count_components(maze),
                },
            )
        except (TypeError, ValueError) as exc:
            output["error"] = str(exc)
        except Exception as exc:
            output["error"] = f"unexpected error during evaluation: {exc}"
        return output


def _build_recommendations(results: Dict[str, Dict[str, Any]]):
    """Derive a comparison summary and textual recommendations."""
    found = [name for name, data in results.items() if data["found_solution"]]
    if not found:
        return {}, [
            "No algorithm found a path between start and end; "
            "check that the points are connected in the maze."
        ]

    fastest = min(found, key=lambda n: results[n]["average_time"])
    fewest = min(found, key=lambda n: results[n]["explored_nodes_count"])
    shortest_len = min(results[n]["path_length"] for n in found)
    shortest = min(found, key=lambda n: results[n]["path_length"])
    comparison = {
        "fastest": fastest,
        "fewest_explored": fewest,
        "shortest_path": shortest,
    }

    recommendations = [
        f"Fastest search: {fastest} (average {results[fastest]['average_time']:.6f} s).",
        f"Fewest explored nodes: {fewest} ({results[fewest]['explored_nodes_count']} nodes).",
        f"Shortest path length: {shortest_len} steps; use BFS or A* when optimality is required.",
    ]
    if "dfs" in found and results["dfs"]["path_length"] > shortest_len:
        recommendations.append(
            f"DFS path length {results['dfs']['path_length']} exceeds the optimal "
            f"{shortest_len}; DFS suits quick single-path discovery only."
        )
    if "astar" in found and "bfs" in found and results["bfs"]["explored_nodes_count"] > 0:
        ratio = results["astar"]["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
        if ratio <= 0.8:
            recommendations.append(
                f"A* explored {ratio:.0%} of BFS nodes; A* is recommended for large or complex mazes."
            )
        else:
            recommendations.append(
                f"A* explored {ratio:.0%} of BFS nodes on this maze; BFS and A* are comparable here."
            )
    if "astar" in found and results["astar"]["path_length"] == shortest_len:
        overall = "astar"
    else:
        overall = shortest
    recommendations.append(f"Overall recommendation: {overall}.")
    return comparison, recommendations


def _format_report(shape, start, end, results, recommendations) -> str:
    """Render a plain-text comparison report."""
    lines = [
        f"Maze shape: {shape[0]}x{shape[1]}",
        f"Start: {start}  End: {end}",
        "",
        f"{'algorithm':<10}{'found':<8}{'avg_time(s)':<16}{'explored':<12}{'path_len':<10}",
    ]
    for name, data in results.items():
        lines.append(
            f"{name:<10}{str(data['found_solution']):<8}"
            f"{data['average_time']:<16.6f}{data['explored_nodes_count']:<12}"
            f"{data['path_length']:<10}"
        )
    lines.append("")
    lines.extend(recommendations)
    return "\n".join(lines)
