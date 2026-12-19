"""Algorithm performance comparison and maze complexity evaluation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms import bfs_solver
from algorithms.common import (check_maze_matrix, farthest_cell, open_neighbors,
                               validate_point, validate_query)
from config import (COMPLEXITY_NORMALIZATION, COMPLEXITY_WEIGHTS, DEFAULT_COMPARE_ALGORITHMS,
                    DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, PATH, SUPPORTED_SOLVERS)
from path_finder import PathFinder


def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _failure(message: str) -> Dict[str, Any]:
    return {"success": False, "error": message, "results": {}, "comparison": {},
            "report": "", "recommendations": []}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder or PathFinder()

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: int = DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: Maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: Names from "dfs", "bfs", "astar" (default: all).
            iterations: Number of repetitions per algorithm (>= 1).

        Returns:
            Dict with success, results, comparison, report, recommendations (list[str]) and error.
        """
        if algorithms is None:
            algorithms = list(DEFAULT_COMPARE_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            return _failure("iterations must be a positive integer")
        if not algorithms:
            return _failure("algorithms list must not be empty")
        names: List[str] = []
        for algo in algorithms:
            norm = str(algo).lower()
            if norm not in SUPPORTED_SOLVERS:
                return _failure(f"unsupported algorithm {algo!r}; choose from {SUPPORTED_SOLVERS}")
            names.append(norm)
        _, _, error = validate_query(maze_matrix, start_point, end_point)
        if error:
            return _failure(error)

        stats: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times, explored, lengths = [], [], []
            found_all = True
            failure = None
            for _ in range(iterations):
                res = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if res.get("error"):
                    failure = res["error"]
                    break
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                found_all = found_all and res["found_solution"]
            if failure is not None:
                stats[name] = {"error": failure}
                continue
            stats[name] = {
                "found_solution": found_all,
                "iterations": iterations,
                "avg_search_time": _mean(times),
                "min_search_time": min(times),
                "max_search_time": max(times),
                "avg_explored_nodes": _mean(explored),
                "path_length": lengths[-1],
            }

        valid = {n: s for n, s in stats.items() if "error" not in s and s["found_solution"]}
        comparison: Dict[str, Any] = {}
        if valid:
            comparison["fastest"] = min(valid, key=lambda n: valid[n]["avg_search_time"])
            comparison["fewest_explored_nodes"] = min(valid, key=lambda n: valid[n]["avg_explored_nodes"])
            comparison["shortest_path"] = min(valid, key=lambda n: valid[n]["path_length"])

        recommendations = self._recommendations(names, stats, valid)
        report = self._report(names, stats, comparison, iterations)
        return {"success": True, "error": None, "iterations": iterations,
                "results": stats, "comparison": comparison,
                "report": report, "recommendations": recommendations}

    def _recommendations(self, names: List[str], stats: Dict[str, Dict[str, Any]],
                         valid: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        if not valid:
            recs.append("No algorithm found a path between start and end; verify maze connectivity.")
            return recs

        shortest = min(s["path_length"] for s in valid.values())
        optimal = [n for n in valid if valid[n]["path_length"] == shortest]
        # Among optimal-length solvers, prefer the fewest explored nodes, then the fastest time.
        best = min(optimal, key=lambda n: (valid[n]["avg_explored_nodes"], valid[n]["avg_search_time"]))
        recs.append(f"Recommended algorithm: {best} (finds an optimal path of length {shortest} "
                    f"while exploring the fewest nodes: {valid[best]['avg_explored_nodes']:.0f}).")

        if "dfs" in valid and valid["dfs"]["path_length"] > shortest:
            extra = valid["dfs"]["path_length"] - shortest
            recs.append(f"DFS path is {extra} cell(s) longer than the shortest path ({shortest}); "
                        "use BFS or A* when path optimality matters.")
        if "bfs" in valid and "astar" in valid:
            bfs_e = valid["bfs"]["avg_explored_nodes"]
            astar_e = valid["astar"]["avg_explored_nodes"]
            if bfs_e > 0 and astar_e < bfs_e:
                reduction = (1 - astar_e / bfs_e) * 100
                recs.append(f"A* explored {astar_e:.0f} nodes versus {bfs_e:.0f} for BFS "
                            f"({reduction:.1f}% fewer) while finding a path of the same length.")
            elif bfs_e > 0:
                recs.append("A* did not reduce the number of explored nodes compared with BFS on "
                            "this maze; BFS is a comparable choice here.")
        if "dfs" in valid:
            recs.append("DFS uses little memory and suits single-path mazes, but its path is not "
                        "guaranteed to be the shortest.")
        if len(valid) > 1:
            fastest = min(valid, key=lambda n: valid[n]["avg_search_time"])
            recs.append(f"Fastest measured run: {fastest}.")
        failed = [n for n in names if n not in valid]
        if failed:
            recs.append(f"Algorithms without a valid path or with errors: {', '.join(failed)}.")
        return recs

    def _report(self, names: List[str], stats: Dict[str, Dict[str, Any]],
                comparison: Dict[str, Any], iterations: int) -> str:
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))",
                 "-" * 60,
                 f"{'algorithm':<10}{'avg time (s)':>16}{'avg explored':>16}{'path length':>14}"]
        for name in names:
            s = stats[name]
            if "error" in s:
                lines.append(f"{name:<10}  error: {s['error']}")
            elif not s["found_solution"]:
                lines.append(f"{name:<10}  no path found")
            else:
                lines.append(f"{name:<10}{s['avg_search_time']:>16.6f}"
                             f"{s['avg_explored_nodes']:>16.1f}{s['path_length']:>14d}")
        if comparison:
            lines.append("-" * 60)
            lines.append(f"Fastest: {comparison['fastest']}; "
                         f"Fewest explored: {comparison['fewest_explored_nodes']}; "
                         f"Shortest path: {comparison['shortest_path']}")
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None,
                            end_point: Any = None) -> Dict[str, Any]:
        """Score maze complexity from path length, branch points and dead ends.

        If start/end are omitted, the first open cell (row-major) is the start
        and the open cell farthest from it is the end.

        Returns:
            Dict with success, complexity_score (0-100), path_length, branch_points,
            dead_ends, open_cells, difficulty, start_point, end_point, path_found, error.
        """
        error = check_maze_matrix(maze_matrix)
        if error:
            return _failure(error)
        open_mask = np.asarray(maze_matrix) == PATH
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return _failure("maze has no open cells")

        if start_point is None:
            first = np.argwhere(open_mask)[0]
            start = (int(first[0]), int(first[1]))
        else:
            start, error = validate_point(maze_matrix, start_point, "start_point")
            if error:
                return _failure(error)
        if end_point is None:
            end = farthest_cell(maze_matrix, start)
        else:
            end, error = validate_point(maze_matrix, end_point, "end_point")
            if error:
                return _failure(error)

        search = bfs_solver.solve(maze_matrix, start, end)
        found = search["found_solution"]
        path_len = search["path_length"] if found else 0

        branch = 0
        dead = 0
        for r, c in np.argwhere(open_mask):
            degree = len(open_neighbors(open_mask, (int(r), int(c))))
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        norm = COMPLEXITY_NORMALIZATION
        weights = COMPLEXITY_WEIGHTS
        path_part = min(1.0, (path_len / open_cells) / norm["path"])
        branch_part = min(1.0, (branch / open_cells) / norm["branch"])
        dead_part = min(1.0, (dead / open_cells) / norm["dead_end"])
        score = 100.0 * (weights["path"] * path_part
                         + weights["branch"] * branch_part
                         + weights["dead_end"] * dead_part)
        score = round(score, 2)

        difficulty = DIFFICULTY_LEVELS[-1][1]
        for bound, label in DIFFICULTY_LEVELS:
            if score < bound:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_len,
            "branch_points": branch,
            "dead_ends": dead,
            "open_cells": open_cells,
            "difficulty": difficulty,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "path_found": found,
        }
