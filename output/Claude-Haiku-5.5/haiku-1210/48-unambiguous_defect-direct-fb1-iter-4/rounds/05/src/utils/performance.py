"""Performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import check_maze, normalize_algorithm, to_point, validate_endpoints
from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_DIFFICULTY,
    PATH,
    SUPPORTED_SOLVERS,
)
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(
        self, maze_matrix, start_point, end_point, algorithms, iterations=DEFAULT_ITERATIONS
    ):
        """Benchmark several solvers on the same maze.

        Returns a dict with keys:
          success, error, results (per algorithm statistics), comparison
          (fastest / fewest explored / shortest path), recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "comparison": {},
            "recommendations": [],
        }
        try:
            if not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise ValueError("algorithms must be a non-empty list")
            names = []
            for algorithm in algorithms:
                key = normalize_algorithm(algorithm, SUPPORTED_SOLVERS)
                if key not in names:
                    names.append(key)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
                raise TypeError("iterations must be an integer")
            if iterations < 1:
                raise ValueError("iterations must be a positive integer")

            maze = check_maze(maze_matrix)
            start, end = validate_endpoints(
                maze, to_point(start_point, "start_point"), to_point(end_point, "end_point")
            )
            validation = self._validator.validate(maze, start, end)
            if not validation["valid"]:
                raise ValueError(f"invalid maze: {validation['error']}")
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        results = {}
        for name in names:
            times, explored = [], []
            last = None
            for _ in range(int(iterations)):
                run = self._finder.solve(name, maze, start, end)
                if not run["success"]:
                    report["error"] = run["error"]
                    return report
                times.append(run["search_time"])
                explored.append(run["explored_nodes_count"])
                last = run
            results[name] = {
                "found_solution": last["found_solution"],
                "path_length": last["path_length"],
                "average_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "average_explored_nodes": float(np.mean(explored)),
                "iterations": int(iterations),
            }

        comparison = self._compare(results)
        recommendations = self._recommend(results, comparison)
        report.update(
            success=True,
            maze_shape=[int(maze.shape[0]), int(maze.shape[1])],
            start_point=[start[0], start[1]],
            end_point=[end[0], end[1]],
            results=results,
            comparison=comparison,
            recommendations=recommendations,
        )
        return report

    @staticmethod
    def _compare(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        comparison = {
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_length": None,
            "shortest_path_algorithms": [],
        }
        if not found:
            return comparison
        shortest_length = min(r["path_length"] for r in found.values())
        comparison.update(
            fastest_algorithm=min(found, key=lambda n: found[n]["average_search_time"]),
            fewest_explored_algorithm=min(
                found, key=lambda n: found[n]["average_explored_nodes"]
            ),
            shortest_path_length=shortest_length,
            shortest_path_algorithms=[
                n for n in found if found[n]["path_length"] == shortest_length
            ],
        )
        return comparison

    @staticmethod
    def _recommend(results, comparison):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No tested algorithm found a path; verify that start and end lie "
                "in the same open region."
            ]
        recs = []
        shortest_length = comparison["shortest_path_length"]
        candidates = comparison["shortest_path_algorithms"]
        best = min(candidates, key=lambda n: found[n]["average_search_time"])
        recs.append(
            f"Recommended algorithm: {best} (optimal path of {shortest_length} cells "
            f"with the lowest average search time among optimal solvers)."
        )
        recs.append(
            f"Fastest average search time: {comparison['fastest_algorithm']} "
            f"({found[comparison['fastest_algorithm']]['average_search_time']:.6f} s)."
        )
        recs.append(
            f"Fewest explored nodes: {comparison['fewest_explored_algorithm']} "
            f"({found[comparison['fewest_explored_algorithm']]['average_explored_nodes']:.1f} nodes)."
        )
        if "dfs" in found and found["dfs"]["path_length"] > shortest_length:
            recs.append(
                f"DFS path ({found['dfs']['path_length']} cells) is longer than the optimal "
                f"{shortest_length} cells; use DFS for single-path or low-memory scenarios."
            )
        if "astar" in found and "bfs" in found and found["bfs"]["average_explored_nodes"] > 0:
            ratio = found["astar"]["average_explored_nodes"] / found["bfs"]["average_explored_nodes"]
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                    f"prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; "
                    f"BFS is comparably efficient for small mazes."
                )
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate structural complexity of a maze.

        Start/end default to the first and last open cells in row-major order.
        Returns a dict with keys: success, error, complexity_score, difficulty,
        difficulty_level (same value as difficulty), path_length, branch_points,
        dead_ends (also repeated under statistics), statistics (path_length,
        branch_points, dead_ends, open_cells, wall_cells, total_cells, density,
        path_found, start_point, end_point).
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "difficulty_level": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "statistics": {},
        }
        try:
            maze = check_maze(maze_matrix)
            validation = self._validator.validate(maze)
            if not validation["valid"]:
                raise ValueError(f"invalid maze: {validation['error']}")

            open_mask = maze == PATH
            cells = np.argwhere(open_mask)
            if start_point is None:
                start = (int(cells[0][0]), int(cells[0][1]))
            else:
                start = to_point(start_point, "start_point")
            if end_point is None:
                end = (int(cells[-1][0]), int(cells[-1][1]))
            else:
                end = to_point(end_point, "end_point")
            start, end = validate_endpoints(maze, start, end)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        height, width = maze.shape
        total_cells = int(maze.size)
        open_cells = int(np.count_nonzero(open_mask))
        wall_cells = total_cells - open_cells

        padded = np.pad(open_mask.astype(np.int32), 1)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )[open_mask]
        dead_ends = int(np.count_nonzero(degree == 1))
        branch_points = int(np.count_nonzero(degree >= 3))

        run = self._finder.solve("bfs", maze, start, end)
        path_found = bool(run["found_solution"])
        path_length = int(run["path_length"]) if path_found else 0

        weights = COMPLEXITY_WEIGHTS
        score = (
            weights["size"] * float(np.sqrt(total_cells))
            + weights["path"] * path_length
            + weights["structure"] * (branch_points + dead_ends)
        )
        score = round(float(score), 2)

        difficulty = EXPERT_DIFFICULTY
        for bound, label in DIFFICULTY_THRESHOLDS:
            if score < bound:
                difficulty = label
                break

        report.update(
            success=True,
            complexity_score=score,
            difficulty=difficulty,
            difficulty_level=difficulty,
            path_length=path_length,
            branch_points=branch_points,
            dead_ends=dead_ends,
            statistics={
                "shape": [height, width],
                "path_length": path_length,
                "path_found": path_found,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "wall_cells": wall_cells,
                "total_cells": total_cells,
                "density": round(open_cells / total_cells, 4),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            },
        )
        return report
