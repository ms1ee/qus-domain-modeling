"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import solve_bfs
from config import DIFFICULTY_THRESHOLDS, PATH, SUPPORTED_SOLVERS
from maze_validator import MazeValidator
from path_finder import PathFinder


def _difficulty_label(score):
    for upper, label in DIFFICULTY_THRESHOLDS:
        if score <= upper:
            return label
    return "expert"


def _junction_stats(maze):
    """Return (branch_points, dead_ends) counts for open cells."""
    open_mask = maze == PATH
    padded = np.pad(open_mask, 1, constant_values=False)
    neighbour_count = (
        padded[:-2, 1:-1].astype(int)
        + padded[2:, 1:-1].astype(int)
        + padded[1:-1, :-2].astype(int)
        + padded[1:-1, 2:].astype(int)
    )
    neighbour_count = neighbour_count * open_mask
    branch_points = int(np.sum(open_mask & (neighbour_count >= 3)))
    dead_ends = int(np.sum(open_mask & (neighbour_count == 1)))
    return branch_points, dead_ends


class PerformanceAnalyzer:
    """Compares path-finding algorithms and evaluates maze complexity."""

    def __init__(self):
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2-D 0/1 array.
            start_point, end_point: [row, col] open cells.
            algorithms: list of "dfs", "bfs", "astar".
            iterations: number of runs per algorithm (int >= 1).

        Returns:
            dict with success, error, results (per-algorithm statistics),
            report (formatted text), recommendations (list[str]), best_algorithm.
        """
        report = MazeValidator().validate_structure(maze_matrix, start_point, end_point)
        if not report["valid"]:
            return self._failure(report["error_message"])
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._failure("algorithms must be a non-empty list")
        names = []
        for algo in algorithms:
            key = algo.lower() if isinstance(algo, str) else None
            if key not in SUPPORTED_SOLVERS:
                return self._failure(f"unsupported algorithm {algo!r}; expected one of {list(SUPPORTED_SOLVERS)}")
            if key not in names:
                names.append(key)
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure("iterations must be a positive integer")

        try:
            maze = np.asarray(maze_matrix, dtype=np.uint8)
            results = {}
            for name in names:
                times, explored = [], []
                last = None
                for _ in range(int(iterations)):
                    run = self.path_finder.solve(name, maze, start_point, end_point)
                    if run["error"] is not None:
                        return self._failure(run["error"])
                    times.append(run["search_time"])
                    explored.append(run["explored_nodes_count"])
                    last = run
                results[name] = {
                    "found_solution": last["found_solution"],
                    "path_length": last["path_length"],
                    "avg_search_time": float(np.mean(times)),
                    "min_search_time": float(np.min(times)),
                    "max_search_time": float(np.max(times)),
                    "avg_explored_nodes": float(np.mean(explored)),
                    "explored_nodes_count": last["explored_nodes_count"],
                }
        except ValueError as exc:
            return self._failure(str(exc))

        recommendations = self._recommend(results)
        best = self._best_algorithm(results)
        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "results": results,
            "report": self._format_report(results, int(iterations)),
            "recommendations": recommendations,
            "best_algorithm": best,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate structural complexity of a maze.

        The complexity score combines the shortest path length between the first
        and last open cells, the number of branch points (>= 3 open neighbours),
        dead ends (exactly 1 open neighbour) and the number of open cells, so
        that larger and more intricate mazes score higher.

        Returns:
            dict with success, error, complexity_score (float), difficulty (str),
            path_length, branch_points, dead_ends, and statistics (dict).
        """
        report = MazeValidator().validate_structure(maze_matrix)
        if not report["valid"]:
            return self._complexity_failure(report["error_message"])
        maze = np.asarray(maze_matrix, dtype=np.uint8)
        open_cells = np.argwhere(maze == PATH)
        if len(open_cells) == 0:
            return self._complexity_failure("maze contains no open (path) cells")

        start = [int(open_cells[0][0]), int(open_cells[0][1])]
        end = [int(open_cells[-1][0]), int(open_cells[-1][1])]
        bfs = solve_bfs(maze, start, end)
        path_length = bfs["path_length"] if bfs["found_solution"] else 0
        branch_points, dead_ends = _junction_stats(maze)
        open_count = int(len(open_cells))
        wall_count = int(maze.size - open_count)

        score = round(
            0.5 * path_length + 1.0 * branch_points + 0.5 * dead_ends + 0.05 * open_count, 2
        )
        difficulty = _difficulty_label(score)
        statistics = {
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
            "open_cells": open_count,
            "wall_cells": wall_count,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": statistics,
        }

    @staticmethod
    def _recommend(results):
        recs = []
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between start and end; verify the maze is connected "
                "and that the endpoints are open cells."
            ]
        shortest = min(v["path_length"] for v in found.values())
        optimal = [k for k, v in found.items() if v["path_length"] == shortest]
        best_optimal = min(optimal, key=lambda k: found[k]["avg_search_time"])
        recs.append(
            f"Recommended for shortest path: {best_optimal} "
            f"(path length {shortest}, avg time {found[best_optimal]['avg_search_time']:.6f}s)."
        )
        fastest = min(found, key=lambda k: found[k]["avg_search_time"])
        if fastest != best_optimal:
            recs.append(f"{fastest} is the fastest overall, but its path may not be optimal.")
        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            recs.append(
                "DFS path is longer than the optimal path; avoid DFS when path quality matters."
            )
        if "astar" in found and "bfs" in found:
            a_nodes = found["astar"]["avg_explored_nodes"]
            b_nodes = found["bfs"]["avg_explored_nodes"]
            if a_nodes < b_nodes:
                recs.append(
                    f"A* explored {a_nodes:.0f} nodes versus {b_nodes:.0f} for BFS; prefer A* for large mazes."
                )
            else:
                recs.append("A* did not reduce explored nodes on this maze; BFS is comparable.")
        for name, data in results.items():
            if not data["found_solution"]:
                recs.append(f"{name} failed to find a path.")
        return recs

    @staticmethod
    def _best_algorithm(results):
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            return None
        shortest = min(v["path_length"] for v in found.values())
        optimal = [k for k, v in found.items() if v["path_length"] == shortest]
        return min(optimal, key=lambda k: found[k]["avg_search_time"])

    @staticmethod
    def _format_report(results, iterations):
        lines = [
            f"Algorithm performance comparison ({iterations} iteration(s))",
            f"{'algorithm':<10}{'found':<8}{'path_len':>10}{'avg_time(s)':>14}{'avg_explored':>16}",
        ]
        for name, data in results.items():
            lines.append(
                f"{name:<10}{str(data['found_solution']):<8}{data['path_length']:>10}"
                f"{data['avg_search_time']:>14.6f}{data['avg_explored_nodes']:>16.1f}"
            )
        return "\n".join(lines)

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "iterations": None,
            "results": {},
            "report": "",
            "recommendations": [],
            "best_algorithm": None,
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "path_length": None,
            "branch_points": None,
            "dead_ends": None,
            "statistics": {},
        }
