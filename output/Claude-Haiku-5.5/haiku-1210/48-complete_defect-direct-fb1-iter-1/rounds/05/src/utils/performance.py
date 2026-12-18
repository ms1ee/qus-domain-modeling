"""Performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import check_maze_matrix, normalize_algorithm_name
from config import DEFAULT_CONFIG, difficulty_level
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


def default_start(maze):
    """Top-left open cell (preferring [0, 0]) as [row, col]."""
    if maze[0, 0] == 0:
        return [0, 0]
    first = np.argwhere(maze == 0)[0]
    return [int(first[0]), int(first[1])]


def default_end(maze):
    """Bottom-right open cell (preferring the last cell) as [row, col]."""
    rows, cols = maze.shape
    if maze[rows - 1, cols - 1] == 0:
        return [rows - 1, cols - 1]
    last = np.argwhere(maze == 0)[-1]
    return [int(last[0]), int(last[1])]


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    @staticmethod
    def _compare_failure(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "report": "",
            "recommendations": [],
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=3):
        """Run each algorithm ``iterations`` times and compare the results.

        Returns a dict with keys success, error, results (per algorithm stats),
        report (text table) and recommendations (list[str]).
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            return self._compare_failure(error)
        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, (str, bytes)) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._compare_failure("algorithms must be a non-empty list of algorithm names")
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._compare_failure(f"iterations must be a positive integer, got {iterations!r}")

        names = []
        supported = self.path_finder.available_algorithms()
        for algorithm in algorithms:
            key = normalize_algorithm_name(algorithm)
            if key not in supported:
                return self._compare_failure(
                    f"unsupported algorithm {algorithm!r}; choose from {supported}"
                )
            if key not in names:
                names.append(key)

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                outcome = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if outcome["error"] is not None:
                    return self._compare_failure(outcome["error"])
                times.append(outcome["search_time"])
                last = outcome
            results[name] = {
                "found_solution": last["found_solution"],
                "avg_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "iterations": int(iterations),
            }

        return {
            "success": True,
            "error": None,
            "results": results,
            "report": self._format_report(results, int(iterations)),
            "recommendations": self._recommendations(results),
        }

    @staticmethod
    def _format_report(results, iterations):
        lines = [
            f"Algorithm performance comparison ({iterations} iteration(s))",
            "-" * 78,
            f"{'Algorithm':<11}{'Found':<8}{'Avg time (s)':<16}{'Min (s)':<14}"
            f"{'Max (s)':<14}{'Explored':<11}{'Path len':<9}",
        ]
        for name, stats in results.items():
            lines.append(
                f"{name.upper():<11}{str(stats['found_solution']):<8}"
                f"{stats['avg_time']:<16.6f}{stats['min_time']:<14.6f}"
                f"{stats['max_time']:<14.6f}{stats['explored_nodes_count']:<11}"
                f"{stats['path_length']:<9}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommendations(results):
        recommendations = []
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            recommendations.append(
                "No algorithm found a path; verify the start/end points and maze connectivity."
            )
            return recommendations

        fastest = min(found, key=lambda k: found[k]["avg_time"])
        recommendations.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({found[fastest]['avg_time']:.6f}s); prefer it when speed matters most."
        )

        fewest = min(found, key=lambda k: found[k]["explored_nodes_count"])
        recommendations.append(
            f"{fewest.upper()} explored the fewest nodes ({found[fewest]['explored_nodes_count']}); "
            "prefer it when node expansions or memory are the constraint."
        )

        best_length = min(v["path_length"] for v in found.values())
        shortest = [k.upper() for k, v in found.items() if v["path_length"] == best_length]
        recommendations.append(
            f"Shortest path length is {best_length} coordinate(s), found by: {', '.join(shortest)}."
        )
        for name, stats in found.items():
            extra = stats["path_length"] - best_length
            if extra > 0:
                recommendations.append(
                    f"{name.upper()} path is {extra} coordinate(s) longer than optimal; "
                    "use BFS or A* when optimality matters."
                )

        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes_count"]
            astar_explored = found["astar"]["explored_nodes_count"]
            if bfs_explored > 0 and astar_explored < bfs_explored:
                reduction = (1 - astar_explored / bfs_explored) * 100
                recommendations.append(
                    f"A* explored {reduction:.1f}% fewer nodes than BFS while keeping an optimal path; "
                    "prefer A* for large or complex mazes."
                )
            else:
                recommendations.append(
                    "A* did not reduce explored nodes compared with BFS on this maze; BFS is adequate."
                )
        return recommendations

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Returns a dict with success, error, complexity_score (0-100),
        difficulty (Easy/Medium/Hard/Expert) and statistics (path_length,
        path_found, open_cells, branch_points, dead_ends, path_ratio, ...).
        Branch points are open cells with 3+ open neighbours; dead ends have
        exactly one open neighbour.
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            return self._complexity_failure(error)
        maze = np.asarray(maze_matrix)
        open_mask = maze == 0
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            return self._complexity_failure("maze has no open cells")

        if start_point is None:
            start_point = default_start(maze)
        if end_point is None:
            end_point = default_end(maze)

        outcome = self.path_finder.solve("bfs", maze, start_point, end_point)
        if outcome["error"] is not None:
            return self._complexity_failure(outcome["error"])
        # Path length in steps (edges) for complexity scoring.
        path_length = max(outcome["path_length"] - 1, 0) if outcome["found_solution"] else 0

        padded = np.pad(open_mask.astype(np.int64), 1, constant_values=0)
        neighbour_counts = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        ) * open_mask
        branch_points = int(np.count_nonzero(neighbour_counts >= 3))
        dead_ends = int(np.count_nonzero(neighbour_counts == 1))

        path_ratio = path_length / open_cells
        branch_ratio = branch_points / open_cells
        dead_ratio = dead_ends / open_cells
        raw = (
            0.5 * min(1.0, path_ratio * 4)
            + 0.25 * min(1.0, branch_ratio * 5)
            + 0.25 * min(1.0, dead_ratio * 5)
        )
        score = round(100.0 * raw, 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty_level(score, DEFAULT_CONFIG["difficulty_thresholds"]),
            "statistics": {
                "path_length": int(path_length),
                "path_found": bool(outcome["found_solution"]),
                "start_point": [int(start_point[0]), int(start_point[1])],
                "end_point": [int(end_point[0]), int(end_point[1])],
                "open_cells": open_cells,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "path_ratio": round(path_ratio, 4),
            },
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
        }
