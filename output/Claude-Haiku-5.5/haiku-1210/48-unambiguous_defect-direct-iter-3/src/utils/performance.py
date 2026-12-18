"""Algorithm comparison and maze complexity analysis."""

import math

import numpy as np

from algorithms.bfs_solver import bfs_solve
from algorithms.grid_utils import PATH_VALUE, ensure_binary, validate_maze_matrix
from maze_validator import MazeValidator
from path_finder import PathFinder, normalize_algorithm_name


def _difficulty_level(score):
    if score < 25:
        return "easy"
    if score < 50:
        return "medium"
    if score < 75:
        return "hard"
    return "expert"


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=1):
        """Run several algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: 2-D 0/1 maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names ("dfs", "bfs", "astar").
            iterations: number of timed runs per algorithm (positive int).

        Returns:
            dict with success, error, results (per algorithm), time_comparison,
            explored_nodes_comparison, path_length_comparison, summary and
            recommendations (list[str]).
        """
        def failure(message):
            return {
                "success": False,
                "error": message,
                "results": {},
                "time_comparison": {},
                "explored_nodes_comparison": {},
                "path_length_comparison": {},
                "summary": {},
                "recommendations": [],
            }

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return failure("iterations must be a positive integer")
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return failure("algorithms must be a non-empty list of algorithm names")
        names = []
        for algorithm in algorithms:
            key = normalize_algorithm_name(algorithm)
            if key is None:
                return failure(f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar")
            if key not in names:
                names.append(key)
        try:
            validate_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return failure(str(exc))

        finder = PathFinder()
        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                last = finder.solve(name, maze_matrix, start_point, end_point)
                if last["error"]:
                    return failure(f"{name} failed: {last['error']}")
                times.append(last["search_time"])
            results[name] = {
                "found_solution": last["found_solution"],
                "average_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "iterations": int(iterations),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
            }

        time_cmp = {name: results[name]["average_time"] for name in names}
        explored_cmp = {name: results[name]["explored_nodes_count"] for name in names}
        path_cmp = {name: results[name]["path_length"] for name in names}
        found = [name for name in names if results[name]["found_solution"]]
        summary = {}
        if found:
            summary["fastest"] = min(found, key=lambda n: results[n]["average_time"])
            summary["fewest_explored"] = min(found, key=lambda n: results[n]["explored_nodes_count"])
            summary["shortest_path"] = min(found, key=lambda n: results[n]["path_length"])

        return {
            "success": True,
            "error": None,
            "results": results,
            "time_comparison": time_cmp,
            "explored_nodes_comparison": explored_cmp,
            "path_length_comparison": path_cmp,
            "summary": summary,
            "recommendations": self._recommend(results, names, found),
        }

    @staticmethod
    def _recommend(results, names, found):
        if not found:
            return ["No algorithm found a path: verify the start/end points and maze connectivity."]
        recommendations = []
        fastest = min(found, key=lambda n: results[n]["average_time"])
        recommendations.append(
            f"Fastest average search time: {fastest} ({results[fastest]['average_time']:.6f} s)"
        )
        shortest = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == shortest]
        best_optimal = min(optimal, key=lambda n: results[n]["explored_nodes_count"])
        recommendations.append(
            f"Shortest path length is {shortest} cells; {best_optimal} gives an optimal path "
            f"with the fewest explored nodes among optimal solvers"
        )
        for name in found:
            extra = results[name]["path_length"] - shortest
            if extra > 0:
                recommendations.append(
                    f"{name} path is {extra} cells longer than optimal; avoid it when path quality matters"
                )
        if "astar" in found and "bfs" in found and results["bfs"]["explored_nodes_count"] > 0:
            ratio = results["astar"]["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
            if ratio < 0.8:
                recommendations.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; recommended for complex mazes"
                )
            else:
                recommendations.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; BFS is comparable here"
                )
        if "dfs" in found and "dfs" not in optimal:
            recommendations.append("DFS is memory-light for single-path search but does not guarantee the shortest path")
        missing = [n for n in names if n not in found]
        if missing:
            recommendations.append(f"No path found by: {', '.join(missing)}")
        overall = "astar" if "astar" in optimal else ("bfs" if "bfs" in optimal else best_optimal)
        recommendations.append(f"Overall recommendation: {overall}")
        return recommendations

    def evaluate_complexity(self, maze_matrix):
        """Compute structural statistics and a complexity score for a maze.

        The score is 100 * (1 - exp(-raw / 60)) where
        raw = 0.4 * shortest path length + 0.3 * branch points + 0.3 * dead ends,
        from the first to the last passage cell. Larger mazes with longer paths
        and more junctions therefore score higher.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (maze_shape, open_cells, wall_cells, path_length, branch_points,
            dead_ends, open_ratio).
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
            ensure_binary(grid)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty": None, "statistics": {}}
        validation = self._validator.validate(grid)
        if not validation["valid"]:
            return {"success": False, "error": validation["error_message"], "complexity_score": None,
                    "difficulty": None, "statistics": {}}

        open_mask = grid == PATH_VALUE
        open_positions = np.argwhere(open_mask)
        start = [int(v) for v in open_positions[0]]
        end = [int(v) for v in open_positions[-1]]
        path_length = bfs_solve(grid, start, end)["path_length"]

        padded = np.pad(open_mask.astype(np.int32), 1, mode="constant", constant_values=0)
        degree = padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        raw = 0.4 * path_length + 0.3 * branch_points + 0.3 * dead_ends
        score = round(100.0 * (1.0 - math.exp(-raw / 60.0)), 2)
        open_cells = int(np.count_nonzero(open_mask))
        total = grid.size
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": _difficulty_level(score),
            "statistics": {
                "maze_shape": [int(grid.shape[0]), int(grid.shape[1])],
                "open_cells": open_cells,
                "wall_cells": total - open_cells,
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_ratio": round(open_cells / total, 4),
            },
        }
