"""Algorithm performance comparison and maze complexity evaluation."""

import math
import numbers

import numpy as np

from config import (
    COMPLEXITY_DIFFICULTY_LEVELS,
    COMPLEXITY_EXPERT_LABEL,
    DEFAULT_ITERATIONS,
    MAX_ITERATIONS,
    PATH,
    SOLVER_ALGORITHMS,
    normalize_algorithm_name,
)
from maze_validator import MazeValidator
from path_finder import PathFinder


def _is_int(value):
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=DEFAULT_ITERATIONS):
        """Benchmark the given algorithms and produce a report with recommendations."""
        report = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }
        if not _is_int(iterations) or iterations < 1 or iterations > MAX_ITERATIONS:
            report["error"] = f"iterations must be an integer between 1 and {MAX_ITERATIONS}"
            return report
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            report["error"] = "algorithms must be a non-empty list of algorithm names"
            return report

        names = []
        for algorithm in algorithms:
            name = normalize_algorithm_name(algorithm)
            if name not in SOLVER_ALGORITHMS:
                report["error"] = f"unsupported algorithm {algorithm!r}; expected one of {list(SOLVER_ALGORITHMS)}"
                return report
            if name not in names:
                names.append(name)

        if start_point is None or end_point is None:
            report["error"] = "start_point and end_point are required"
            return report
        check = self._validator.validate_format(maze_matrix, start_point, end_point)
        if not check["valid"]:
            report["error"] = check["message"]
            return report

        for name in names:
            times = []
            last = None
            for _ in range(iterations):
                outcome = self._finder.solve(name, maze_matrix, start_point, end_point)
                if outcome.get("error"):
                    report["error"] = outcome["error"]
                    return report
                times.append(outcome["search_time"])
                last = outcome
            stats = {
                "found_solution": last["found_solution"],
                "average_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
            }
            report["results"][name] = stats
            report["time_comparison"][name] = stats["average_time"]
            report["explored_comparison"][name] = stats["explored_nodes_count"]
            report["path_length_comparison"][name] = stats["path_length"]

        report["algorithms"] = names
        report["iterations"] = iterations
        report["recommendations"] = self._recommend(report["results"])
        report["success"] = True
        return report

    @staticmethod
    def _recommend(results):
        found = {name: stats for name, stats in results.items() if stats["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between the start and end points; "
                "check maze connectivity and endpoint positions."
            ]
        recommendations = []
        shortest = min(stats["path_length"] for stats in found.values())
        optimal = [name for name, stats in found.items() if stats["path_length"] == shortest]

        fastest = min(found, key=lambda n: found[n]["average_time"])
        recommendations.append(
            f"Fastest average search time: {fastest} ({found[fastest]['average_time']:.6f} s)."
        )
        fewest = min(found, key=lambda n: found[n]["explored_nodes_count"])
        recommendations.append(
            f"Fewest explored nodes: {fewest} ({found[fewest]['explored_nodes_count']} nodes)."
        )
        recommendations.append(f"Shortest path length: {shortest} nodes; optimal algorithms: {', '.join(optimal)}.")

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            recommendations.append(
                f"DFS path ({found['dfs']['path_length']} nodes) is longer than the optimal path; "
                "use BFS or A* when the shortest path is required."
            )
        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            recommendations.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")

        if "astar" in optimal:
            recommended = "astar"
            reason = "optimal path with the fewest node expansions for complex mazes"
        elif "bfs" in optimal:
            recommended = "bfs"
            reason = "guaranteed shortest path for multi-path mazes"
        else:
            recommended = optimal[0]
            reason = "fastest option that found a path"
        recommendations.append(f"Recommended algorithm: {recommended} ({reason}).")
        return recommendations

    def evaluate_complexity(self, maze_matrix):
        """Compute a 0-100 complexity score plus structural statistics and a difficulty level."""
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "statistics": {},
        }
        check = self._validator.validate_format(maze_matrix)
        if not check["valid"]:
            report["error"] = check["message"]
            return report

        arr = np.asarray(maze_matrix).astype(np.uint8)
        mask = arr == PATH
        open_cells = int(np.count_nonzero(mask))
        if open_cells == 0:
            report["error"] = "maze has no open (path) cells"
            return report

        padded = np.pad(mask.astype(np.int32), 1)
        neighbour_count = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(mask & (neighbour_count >= 3)))
        dead_ends = int(np.count_nonzero(mask & (neighbour_count == 1)))

        open_idx = np.argwhere(mask)
        start = [int(open_idx[0][0]), int(open_idx[0][1])]
        end = [int(open_idx[-1][0]), int(open_idx[-1][1])]
        solved = self._finder.solve("astar", arr, start, end)
        path_length = solved["path_length"] if solved["found_solution"] else 0

        total_cells = int(arr.size)
        size_score = min(1.0, math.log10(max(total_cells, 1)) / 4.0)
        branch_ratio = branch_points / open_cells
        dead_ratio = dead_ends / open_cells
        path_ratio = path_length / open_cells
        score = 100.0 * (
            0.4 * size_score
            + 0.2 * min(1.0, branch_ratio * 5.0)
            + 0.2 * min(1.0, dead_ratio * 10.0)
            + 0.2 * min(1.0, path_ratio * 5.0)
        )
        score = round(score, 2)

        difficulty = COMPLEXITY_EXPERT_LABEL
        for bound, label in COMPLEXITY_DIFFICULTY_LEVELS:
            if score < bound:
                difficulty = label
                break

        report.update(
            success=True,
            complexity_score=score,
            difficulty_level=difficulty,
            statistics={
                "matrix_shape": [int(arr.shape[0]), int(arr.shape[1])],
                "total_cells": total_cells,
                "open_cells": open_cells,
                "wall_cells": total_cells - open_cells,
                "path_length": path_length,
                "path_found": bool(solved["found_solution"]),
                "start_point": start,
                "end_point": end,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "branch_ratio": round(branch_ratio, 4),
                "dead_end_ratio": round(dead_ratio, 4),
            },
        )
        return report


def format_comparison_report(report):
    """Render a compare_algorithms report as readable text."""
    if not report.get("success"):
        return f"Comparison failed: {report.get('error')}"
    lines = [f"Algorithm comparison ({report['iterations']} iteration(s))"]
    header = f"{'algorithm':<10}{'found':<8}{'avg time (s)':<16}{'explored':<12}{'path length':<12}"
    lines.append(header)
    lines.append("-" * len(header))
    for name in report["algorithms"]:
        stats = report["results"][name]
        lines.append(
            f"{name:<10}{str(stats['found_solution']):<8}{stats['average_time']:<16.6f}"
            f"{stats['explored_nodes_count']:<12}{stats['path_length']:<12}"
        )
    lines.append("Recommendations:")
    lines.extend(f"  - {text}" for text in report["recommendations"])
    return "\n".join(lines)
