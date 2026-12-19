"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import count_open_components, normalize_point, open_neighbors, validate_grid
from path_finder import PathFinder


def _difficulty_for_score(score):
    if score < 25:
        return "easy"
    if score < 45:
        return "medium"
    if score < 65:
        return "hard"
    return "expert"


class PerformanceAnalyzer:
    """Compares solving algorithms and evaluates maze complexity."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, path_finder=None, iterations=3):
        self.path_finder = path_finder if path_finder is not None else PathFinder()
        self.iterations = iterations

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm repeatedly and build a comparison report.

        Args:
            maze_matrix: maze matrix (0 open, 1 wall).
            start_point, end_point: [row, column] coordinates.
            algorithms: list of algorithm names ("dfs", "bfs", "astar");
                        None uses all three.
            iterations: number of test iterations per algorithm (>= 1).

        Returns:
            dict with algorithms (per-algorithm statistics), time_comparison,
            explored_comparison, path_length_comparison, report_text,
            recommendations (list[str]) and error (None or message).
        """
        report = {
            "algorithms": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "report_text": "",
            "recommendations": [],
            "error": None,
        }
        try:
            grid = validate_grid(maze_matrix)
            if algorithms is None:
                algorithms = list(self.DEFAULT_ALGORITHMS)
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
                raise TypeError("algorithms must be a list of names such as ['dfs', 'bfs', 'astar']")
            names = []
            for algorithm in algorithms:
                if not isinstance(algorithm, str):
                    raise TypeError("each algorithm name must be a string")
                key = algorithm.strip().lower()
                if key not in PathFinder.ALGORITHMS:
                    raise ValueError(f"unknown algorithm '{algorithm}'")
                if key not in names:
                    names.append(key)
            if not names:
                raise ValueError("at least one algorithm must be given")
            if iterations is None:
                iterations = self.iterations
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
                raise TypeError("iterations must be an integer")
            iterations = int(iterations)
            if iterations < 1:
                raise ValueError(f"iterations must be at least 1, got {iterations}")

            for name in names:
                times, explored, lengths, found_flags = [], [], [], []
                for _ in range(iterations):
                    outcome = self.path_finder.solve(name, grid, start_point, end_point)
                    if outcome["error"]:
                        raise ValueError(f"{name}: {outcome['error']}")
                    times.append(outcome["search_time"])
                    explored.append(outcome["explored_nodes_count"])
                    lengths.append(outcome["path_length"])
                    found_flags.append(outcome["found_solution"])
                stats = {
                    "found_solution": all(found_flags),
                    "avg_search_time": float(np.mean(times)),
                    "min_search_time": float(np.min(times)),
                    "max_search_time": float(np.max(times)),
                    "avg_explored_nodes": float(np.mean(explored)),
                    "path_length": int(lengths[0]),
                    "iterations": iterations,
                }
                report["algorithms"][name] = stats
                report["time_comparison"][name] = stats["avg_search_time"]
                report["explored_comparison"][name] = stats["avg_explored_nodes"]
                report["path_length_comparison"][name] = stats["path_length"]

            report["recommendations"] = self._recommend(report["algorithms"], names)
            report["report_text"] = self._format_report(report)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report

    def _recommend(self, stats, names):
        recommendations = []
        found = [n for n in names if stats[n]["found_solution"]]
        if not found:
            recommendations.append(
                "No algorithm found a path; check the start/end points and maze connectivity."
            )
            return recommendations

        fastest = min(found, key=lambda n: stats[n]["avg_search_time"])
        recommendations.append(f"Fastest on this maze: {fastest}.")
        fewest = min(found, key=lambda n: stats[n]["avg_explored_nodes"])
        recommendations.append(f"Explores the fewest nodes: {fewest}.")

        shortest = min(stats[n]["path_length"] for n in found)
        optimal = [n for n in found if stats[n]["path_length"] == shortest]
        recommendations.append(
            f"Shortest path length is {shortest}; optimal algorithms here: {', '.join(optimal)}."
        )
        if "dfs" in found and stats["dfs"]["path_length"] > shortest:
            extra = stats["dfs"]["path_length"] - shortest
            recommendations.append(
                f"DFS path is {extra} steps longer than optimal; prefer BFS or A* when path quality matters."
            )
        if "astar" in found and "bfs" in found and stats["bfs"]["avg_explored_nodes"] > 0:
            ratio = stats["astar"]["avg_explored_nodes"] / stats["bfs"]["avg_explored_nodes"]
            recommendations.append(
                f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze."
            )
        if "dfs" in found and len(found) > 1:
            recommendations.append(
                "DFS suits single-path mazes with low memory use; A* suits complex mazes; BFS suits multi-path mazes."
            )
        return recommendations

    def _format_report(self, report):
        lines = ["Algorithm performance comparison", "-" * 34]
        lines.append(f"{'algorithm':<10}{'avg time (s)':>16}{'avg explored':>16}{'path length':>14}")
        for name, stats in report["algorithms"].items():
            lines.append(
                f"{name:<10}{stats['avg_search_time']:>16.6f}"
                f"{stats['avg_explored_nodes']:>16.1f}{stats['path_length']:>14d}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"  - {text}" for text in report["recommendations"])
        return "\n".join(lines)

    def analyze_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Defaults: start is the first open cell and end is the last open cell
        in row-major order when no points are given.

        Returns:
            dict with complexity_score (float 0-100), path_length (int),
            branch_points (int), dead_ends (int), difficulty_level (str),
            solvable (bool), open_cells (int) and error (None or message).
        """
        report = {
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "unknown",
            "solvable": False,
            "open_cells": 0,
            "error": None,
        }
        try:
            grid = validate_grid(maze_matrix)
            open_mask = grid == 0
            cells = [(int(r), int(c)) for r, c in zip(*np.nonzero(open_mask))]
            if not cells:
                raise ValueError("maze has no open cells")
            start = normalize_point(start_point, grid.shape, "start_point") if start_point is not None else cells[0]
            end = normalize_point(end_point, grid.shape, "end_point") if end_point is not None else cells[-1]
            if not open_mask[start] or not open_mask[end]:
                raise ValueError("start and end points must be open cells")

            branch_points = 0
            dead_ends = 0
            for cell in cells:
                degree = sum(1 for _ in open_neighbors(open_mask, cell))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            outcome = BFSSolver().solve(grid, list(start), list(end))
            n_cells = len(cells)
            report.update(
                branch_points=branch_points,
                dead_ends=dead_ends,
                open_cells=n_cells,
                solvable=outcome["found_solution"] and count_open_components(open_mask) == 1,
            )
            if outcome["found_solution"]:
                path_length = outcome["path_length"]
                path_ratio = path_length / n_cells
                branch_ratio = branch_points / n_cells
                dead_ratio = dead_ends / n_cells
                score = 100.0 * min(1.0, path_ratio + 0.5 * branch_ratio + 0.25 * dead_ratio)
                report.update(
                    path_length=path_length,
                    complexity_score=round(score, 2),
                    difficulty_level=_difficulty_for_score(score),
                )
            else:
                report.update(path_length=0, complexity_score=100.0, difficulty_level="unsolvable")
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report
