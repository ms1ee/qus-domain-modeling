"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from config import (
    COMPLEXITY_LEVELS,
    DEFAULT_ITERATIONS,
    ASTAR_EFFICIENCY_THRESHOLD,
    EXPERT_LEVEL,
    PASSAGE,
    SUPPORTED_SOLVERS,
)
from maze_utils import (
    check_point,
    default_endpoints,
    ensure_maze_array,
    open_cells_count,
    passable_neighbors,
)
from path_finder import PathFinder, normalize_solver_name


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    @staticmethod
    def _resolve_endpoints(maze, start_point, end_point):
        default_start, default_end = default_endpoints(maze)
        start = default_start if start_point is None else check_point(maze, start_point, "start_point")
        end = default_end if end_point is None else check_point(maze, end_point, "end_point")
        return start, end

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(SUPPORTED_SOLVERS)
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for alg in algorithms:
            canonical = normalize_solver_name(alg)
            if canonical is None:
                raise ValueError(
                    f"unsupported algorithm {alg!r}; choose from {list(SUPPORTED_SOLVERS)}"
                )
            if canonical not in names:
                names.append(canonical)
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if iterations is None:
            return DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError(f"iterations must be an integer, got {iterations!r}")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None,
                           iterations=DEFAULT_ITERATIONS):
        """Benchmark algorithms on one maze.

        Args:
            maze_matrix: Maze matrix.
            start_point: Starting [row, col] (None uses the first open cell).
            end_point: Ending [row, col] (None uses the last open cell).
            algorithms: List of "dfs", "bfs", "astar" (default: all; spelling variants accepted).
            iterations: Number of repetitions per algorithm.

        Returns:
            dict: success, error, results (per algorithm statistics), comparison
            (fastest, fewest explored, shortest path), report (text table),
            recommendations (list of str).
        """
        def failure(message):
            return {"success": False, "error": message, "results": {}, "comparison": {},
                    "report": "", "recommendations": []}

        try:
            maze = ensure_maze_array(maze_matrix)
            start, end = self._resolve_endpoints(maze, start_point, end_point)
            algs = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except ValueError as exc:
            return failure(str(exc))

        results = {}
        for alg in algs:
            times, explored, lengths = [], [], []
            found_all = True
            error = None
            for _ in range(iters):
                res = self._finder.solve(alg, maze, start, end)
                if res.get("error"):
                    error = res["error"]
                    break
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                found_all = found_all and res["found_solution"]
            if error is not None:
                results[alg] = {"algorithm": alg, "error": error}
                continue
            results[alg] = {
                "algorithm": alg,
                "error": None,
                "found_solution": bool(found_all),
                "average_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "average_explored_nodes": float(np.mean(explored)),
                "path_length": int(lengths[-1]),
                "iterations": iters,
            }

        solved = {a: r for a, r in results.items() if r.get("found_solution")}
        comparison = {}
        recommendations = []
        if solved:
            comparison["fastest"] = min(solved, key=lambda a: solved[a]["average_search_time"])
            comparison["fewest_explored_nodes"] = min(
                solved, key=lambda a: solved[a]["average_explored_nodes"])
            comparison["shortest_path"] = min(solved, key=lambda a: solved[a]["path_length"])
            shortest_len = solved[comparison["shortest_path"]]["path_length"]
            comparison["shortest_path_length"] = shortest_len

            for alg, res in solved.items():
                if res["path_length"] > shortest_len:
                    recommendations.append(
                        f"{alg.upper()} found a path of length {res['path_length']}, longer than "
                        f"the optimal {shortest_len}; prefer BFS or A* when the shortest path matters."
                    )
            fastest = comparison["fastest"]
            recommendations.append(
                f"{fastest.upper()} had the lowest average search time; "
                f"it is a good choice for quick single queries."
            )
            if "bfs" in solved and "astar" in solved:
                bfs_explored = solved["bfs"]["average_explored_nodes"]
                astar_explored = solved["astar"]["average_explored_nodes"]
                ratio = astar_explored / bfs_explored if bfs_explored > 0 else 1.0
                if ratio <= ASTAR_EFFICIENCY_THRESHOLD:
                    recommendations.append(
                        f"A* explored {(1 - ratio) * 100:.1f}% fewer nodes than BFS; "
                        f"prefer A* for large or complex mazes."
                    )
                else:
                    recommendations.append(
                        "A* offers little exploration savings over BFS on this maze; "
                        "BFS is simple and equally optimal."
                    )
        else:
            recommendations.append(
                "No algorithm found a path between start and end; check maze connectivity."
            )

        lines = [
            f"{'Algorithm':<10}{'Avg time (s)':<16}{'Avg explored':<16}{'Path length':<14}Found",
        ]
        for alg in algs:
            res = results[alg]
            if res.get("error"):
                lines.append(f"{alg:<10}error: {res['error']}")
            else:
                lines.append(
                    f"{alg:<10}{res['average_search_time']:<16.6f}"
                    f"{res['average_explored_nodes']:<16.1f}"
                    f"{res['path_length']:<14}{res['found_solution']}"
                )

        return {
            "success": True,
            "error": None,
            "start_point": list(start),
            "end_point": list(end),
            "results": results,
            "comparison": comparison,
            "report": "\n".join(lines),
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        The score (0-100) is a weighted sum of normalized metrics:
          40% solution path length relative to open cells (capped),
          30% branch point ratio (cells with 3+ open neighbours),
          30% dead end ratio (cells with exactly 1 open neighbour).

        Returns:
            dict: success, error, complexity_score, difficulty_level, statistics
            (path_length, branch_points, dead_ends, open_cells, total_cells), reachable,
            start_point, end_point.
        """
        try:
            maze = ensure_maze_array(maze_matrix)
            start, end = self._resolve_endpoints(maze, start_point, end_point)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        open_cells = open_cells_count(maze)
        total_cells = int(maze.size)

        path_res = self._finder.solve("bfs", maze, start, end)
        reachable_flag = bool(path_res["found_solution"])
        path_length = int(path_res["path_length"])

        branch_points = 0
        dead_ends = 0
        for r, c in np.argwhere(maze == PASSAGE):
            degree = len(passable_neighbors(maze, (int(r), int(c))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        denom = max(open_cells, 1)
        path_ratio = path_length / denom
        branch_ratio = branch_points / denom
        dead_ratio = dead_ends / denom
        raw = (0.4 * min(1.0, path_ratio * 2.0)
               + 0.3 * min(1.0, branch_ratio * 5.0)
               + 0.3 * min(1.0, dead_ratio * 5.0))
        score = round(100.0 * raw, 2)

        difficulty = EXPERT_LEVEL
        for threshold, label in COMPLEXITY_LEVELS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "reachable": reachable_flag,
            "start_point": list(start),
            "end_point": list(end),
            "statistics": {
                "path_length": path_length,
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "open_cells": int(open_cells),
                "total_cells": total_cells,
                "density": float(open_cells / total_cells),
            },
        }
