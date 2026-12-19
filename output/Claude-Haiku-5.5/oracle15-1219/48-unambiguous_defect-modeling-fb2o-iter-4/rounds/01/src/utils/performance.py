"""Performance comparison of search algorithms and maze complexity evaluation."""
from __future__ import annotations

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_maze_matrix,
    grid_neighbors,
    open_grid,
)
from config import Config
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity.

    Attributes:
        iterations: default number of timing iterations per algorithm.
    """

    def __init__(self, iterations: int = 3) -> None:
        self.iterations = iterations

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=None) -> dict:
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            dict with keys success, error, time_statistics, explored_node_counts,
            path_lengths, found_solution, recommendations, recommended_algorithm.
        """
        report = {
            "success": False,
            "error": None,
            "time_statistics": {},
            "explored_node_counts": {},
            "path_lengths": {},
            "found_solution": {},
            "recommendations": [],
            "recommended_algorithm": None,
        }
        try:
            iters = self.iterations if iterations is None else iterations
            if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
                raise ValueError("iterations must be a positive integer")
            iters = int(iters)
            if not isinstance(algorithms, (list, tuple)):
                raise ValueError("algorithms must be a list of algorithm names")

            names = []
            for alg in algorithms:
                if not isinstance(alg, str) or alg.lower() not in PathFinder.ALGORITHMS:
                    raise ValueError(
                        f"unknown algorithm {alg!r}; supported: {PathFinder.ALGORITHMS}"
                    )
                if alg.lower() not in names:
                    names.append(alg.lower())
            if len(names) < 2:
                raise ValueError("at least two distinct algorithms are required for comparison")

            finder = PathFinder()
            for name in names:
                times = []
                first = None
                for _ in range(iters):
                    res = finder.solve(name, maze_matrix, start_point, end_point)
                    if res["error"]:
                        raise ValueError(f"{name}: {res['error']}")
                    times.append(res["search_time"])
                    if first is None:
                        first = res
                report["time_statistics"][name] = {
                    "mean": float(np.mean(times)),
                    "min": float(np.min(times)),
                    "max": float(np.max(times)),
                    "iterations": iters,
                }
                report["explored_node_counts"][name] = int(first["explored_nodes_count"])
                report["path_lengths"][name] = int(first["path_length"])
                report["found_solution"][name] = bool(first["found_solution"])

            recs, recommended = self._recommend(names, report)
            report["recommendations"] = recs
            report["recommended_algorithm"] = recommended
            report["success"] = True
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = f"unexpected error during comparison: {exc}"
        return report

    @staticmethod
    def _recommend(names, report):
        found = [n for n in names if report["found_solution"][n]]
        recs = []
        if not found:
            recs.append("No algorithm found a path between the start and end points; "
                        "check maze connectivity.")
            return recs, None

        times = report["time_statistics"]
        fastest = min(found, key=lambda n: times[n]["mean"])
        recs.append(f"Fastest average search time: {fastest} "
                    f"({times[fastest]['mean'] * 1000:.3f} ms).")

        shortest = min(report["path_lengths"][n] for n in found)
        optimal = [n for n in found if report["path_lengths"][n] == shortest]
        recs.append(f"Shortest path length: {shortest} steps (found by: {', '.join(optimal)}).")

        if "bfs" in found and "astar" in found and report["explored_node_counts"]["bfs"] > 0:
            ratio = report["explored_node_counts"]["astar"] / report["explored_node_counts"]["bfs"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")

        if "dfs" in found and report["path_lengths"]["dfs"] > shortest:
            recs.append("DFS does not guarantee the shortest path on this maze; "
                        "prefer BFS or A* when path quality matters.")

        recommended = min(optimal, key=lambda n: times[n]["mean"])
        recs.append(f"Recommended algorithm: {recommended} "
                    "(optimal path with the lowest average search time).")
        return recs, recommended

    def evaluate_complexity(self, maze_matrix) -> dict:
        """Compute structural statistics and a complexity score for a maze.

        The score is path_length + 0.5 * branch_points + 0.5 * dead_ends
        + 0.05 * open_cells, where path_length is the longest shortest path
        between two open cells (double BFS sweep).

        Returns:
            dict with keys success, error, complexity_score, path_length,
            branch_point_count, dead_end_count, open_cell_count,
            difficulty_level, maze_shape.
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "difficulty_level": None,
            "maze_shape": None,
        }
        try:
            arr = check_maze_matrix(maze_matrix)
            validation = MazeValidator().validate(arr)
            if not validation["valid"]:
                raise ValueError("invalid maze: " + "; ".join(validation["error_messages"]))

            grid = open_grid(arr)
            rows, cols = arr.shape
            open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c]]

            branch = 0
            dead = 0
            for node in open_cells:
                degree = len(grid_neighbors(grid, node))
                if degree >= 3:
                    branch += 1
                elif degree == 1:
                    dead += 1

            d1 = bfs_distances(grid, open_cells[0])
            far_a = max(d1, key=d1.get)
            d2 = bfs_distances(grid, far_a)
            far_b = max(d2, key=d2.get)
            path_length = d2[far_b]

            score = path_length + 0.5 * branch + 0.5 * dead + 0.05 * len(open_cells)
            thresholds = Config().get("complexity_thresholds")
            if score < thresholds["easy"]:
                level = "easy"
            elif score < thresholds["medium"]:
                level = "medium"
            elif score < thresholds["hard"]:
                level = "hard"
            else:
                level = "expert"

            report.update(
                success=True,
                complexity_score=round(float(score), 2),
                path_length=int(path_length),
                branch_point_count=int(branch),
                dead_end_count=int(dead),
                open_cell_count=len(open_cells),
                difficulty_level=level,
                maze_shape=(int(rows), int(cols)),
            )
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = f"unexpected error during complexity evaluation: {exc}"
        return report
