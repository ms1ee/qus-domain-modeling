"""Algorithm comparison and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

import config
from algorithms.common import bfs_distances, open_grid, open_neighbors
from maze_validator import MazeValidator
from path_finder import PathFinder


def _build_recommendations(results: Dict[str, Dict[str, Any]], iterations: int) -> List[str]:
    recs: List[str] = []
    valid = {
        n: r for n, r in results.items()
        if r["error"] is None and r["found_solution"]
    }
    for n, r in results.items():
        if r["error"] is not None:
            recs.append(f"{n.upper()} could not be evaluated: {r['error']}")
        elif not r["found_solution"]:
            recs.append(f"{n.upper()} found no path between start and end; check maze connectivity.")

    if not valid:
        recs.append("No algorithm found a path, so no algorithm recommendation can be made.")
        return recs

    shortest = min(r["path_length"] for r in valid.values())
    optimal = [n for n, r in valid.items() if r["path_length"] == shortest]
    for n, r in valid.items():
        if r["path_length"] > shortest:
            recs.append(
                f"{n.upper()} path has {r['path_length']} steps, longer than the optimal {shortest}; "
                "prefer BFS or A* when the shortest path is required."
            )

    if "astar" in valid and "bfs" in valid:
        a = valid["astar"]["avg_explored_nodes"]
        b = valid["bfs"]["avg_explored_nodes"]
        if b > 0:
            reduction = (1 - a / b) * 100
            recs.append(
                f"A* explored {a:.1f} nodes on average versus {b:.1f} for BFS "
                f"({reduction:.1f}% fewer); prefer A* for large or complex mazes."
            )

    fastest = min(valid, key=lambda n: valid[n]["avg_search_time"])
    recs.append(f"{fastest.upper()} had the lowest average search time on this maze.")

    if "dfs" in valid:
        recs.append(
            "DFS keeps memory use low and suits finding any single path, "
            "but it does not guarantee the shortest path."
        )

    best = min(optimal, key=lambda n: valid[n]["avg_explored_nodes"])
    recs.append(
        f"Recommended algorithm: {best.upper()} (optimal length {shortest}, "
        "fewest explored nodes among optimal solvers)."
    )
    if iterations < 3:
        recs.append("Use at least 3 iterations for more stable timing measurements.")
    return recs


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: int = config.DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns a dict with keys:
          success (bool), error (str | None), iterations (int),
          results (dict per algorithm: found_solution, avg/min/max_search_time,
                   avg_explored_nodes, path_length, error),
          comparison (dict: fastest, most_efficient_exploration, shortest_path),
          recommendations (list[str]), report_text (str).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "iterations": None,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "report_text": "",
        }
        try:
            if algorithms is None:
                algorithms = list(config.SUPPORTED_SOLVERS)
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            names: List[str] = []
            for algo in algorithms:
                name = str(algo).strip().lower()
                if name not in config.SUPPORTED_SOLVERS:
                    raise ValueError(
                        f"unsupported algorithm {algo!r}; expected one of {list(config.SUPPORTED_SOLVERS)}"
                    )
                if name not in names:
                    names.append(name)
            if not names:
                raise ValueError("algorithms list must not be empty")
            if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}")

            check = MazeValidator().validate(maze_matrix, start_point, end_point)
            if not check["valid"]:
                raise ValueError(f"invalid input: {check['error_message']}")

            results: Dict[str, Dict[str, Any]] = {}
            for name in names:
                times: List[float] = []
                explored: List[int] = []
                lengths: List[int] = []
                found_all = True
                error: Optional[str] = None
                for _ in range(int(iterations)):
                    res = self._finder.solve(name, maze_matrix, start_point, end_point)
                    if res["error"] is not None:
                        error = res["error"]
                        break
                    times.append(res["search_time"])
                    explored.append(res["explored_nodes_count"])
                    lengths.append(res["path_length"])
                    found_all = found_all and res["found_solution"]
                if error is not None or not times:
                    results[name] = {
                        "found_solution": False, "avg_search_time": None, "min_search_time": None,
                        "max_search_time": None, "avg_explored_nodes": None, "path_length": None,
                        "error": error or "no measurements collected",
                    }
                    continue
                results[name] = {
                    "found_solution": bool(found_all),
                    "avg_search_time": float(np.mean(times)),
                    "min_search_time": float(np.min(times)),
                    "max_search_time": float(np.max(times)),
                    "avg_explored_nodes": float(np.mean(explored)),
                    "path_length": int(lengths[-1]),
                    "error": None,
                }

            valid = {n: r for n, r in results.items() if r["error"] is None and r["found_solution"]}
            comparison: Dict[str, Optional[str]] = {
                "fastest": None,
                "most_efficient_exploration": None,
                "shortest_path": None,
            }
            if valid:
                comparison["fastest"] = min(valid, key=lambda n: valid[n]["avg_search_time"])
                comparison["most_efficient_exploration"] = min(
                    valid, key=lambda n: valid[n]["avg_explored_nodes"])
                comparison["shortest_path"] = min(valid, key=lambda n: valid[n]["path_length"])

            report["results"] = results
            report["comparison"] = comparison
            report["iterations"] = int(iterations)
            report["recommendations"] = _build_recommendations(results, int(iterations))
            report["report_text"] = self._format_report(results, comparison, int(iterations))
            report["success"] = True
        except ValueError as exc:
            report["error"] = str(exc)
        return report

    @staticmethod
    def _format_report(results: Dict[str, Dict[str, Any]], comparison: Dict[str, Any], iterations: int) -> str:
        lines = [
            f"Algorithm performance comparison ({iterations} iteration(s))",
            f"{'algorithm':<10}{'found':<8}{'avg time (s)':<16}{'avg explored':<16}{'path length':<12}",
        ]
        for name, r in results.items():
            if r["error"] is not None:
                lines.append(f"{name:<10}error: {r['error']}")
                continue
            lines.append(
                f"{name:<10}{str(r['found_solution']):<8}{r['avg_search_time']:<16.6f}"
                f"{r['avg_explored_nodes']:<16.1f}{r['path_length']:<12}"
            )
        lines.append(f"fastest: {comparison['fastest']}")
        lines.append(f"most efficient exploration: {comparison['most_efficient_exploration']}")
        lines.append(f"shortest path: {comparison['shortest_path']}")
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate the complexity of a maze.

        The start is the first open cell in row-major order and the end is the
        reachable open cell farthest from it. The path length is the shortest
        distance between them.

        Returns a dict with keys: success, error, complexity_score (0-100),
        difficulty (Easy/Medium/Hard/Expert), path_length, branch_points
        (open cells with 3 or more open neighbours), dead_ends (open cells with
        exactly 1 open neighbour), open_cells, statistics (dict of ratios).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty": None,
            "path_length": None,
            "branch_points": None,
            "dead_ends": None,
            "open_cells": None,
            "statistics": {},
        }
        try:
            check = MazeValidator().validate(maze_matrix)
            if not check["valid"]:
                raise ValueError(f"invalid maze matrix: {check['error_message']}")

            arr = np.asarray(maze_matrix).astype(np.uint8)
            rows, cols = arr.shape
            grid = open_grid(arr)
            open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c]]
            if not open_cells:
                raise ValueError("maze has no open cells")

            start = open_cells[0]
            dist = bfs_distances(grid, rows, cols, start)
            reachable = [(r, c) for r, c in open_cells if dist[r][c] >= 0]
            end = max(reachable, key=lambda p: dist[p[0]][p[1]])
            path_length = dist[end[0]][end[1]]

            branch = 0
            dead = 0
            for r, c in open_cells:
                degree = len(open_neighbors(r, c, grid, rows, cols))
                if degree == 1:
                    dead += 1
                elif degree >= 3:
                    branch += 1

            n_open = len(open_cells)
            n_reach = len(reachable)
            length_ratio = path_length / max(1, n_reach)
            branch_ratio = branch / max(1, n_open)
            dead_ratio = dead / max(1, n_open)
            sat = config.COMPLEXITY_SATURATION
            w = config.COMPLEXITY_WEIGHTS
            raw = (
                w["path"] * min(1.0, length_ratio * sat)
                + w["branch"] * min(1.0, branch_ratio * sat)
                + w["dead_end"] * min(1.0, dead_ratio * sat)
            )
            score = round(100.0 * raw, 2)
            difficulty = "Expert"
            for bound, label in config.DIFFICULTY_THRESHOLDS:
                if score < bound:
                    difficulty = label
                    break

            result.update({
                "success": True,
                "complexity_score": score,
                "difficulty": difficulty,
                "path_length": int(path_length),
                "branch_points": int(branch),
                "dead_ends": int(dead),
                "open_cells": int(n_open),
                "statistics": {
                    "start_point": [int(start[0]), int(start[1])],
                    "end_point": [int(end[0]), int(end[1])],
                    "reachable_cells": int(n_reach),
                    "path_length_ratio": round(length_ratio, 4),
                    "branch_ratio": round(branch_ratio, 4),
                    "dead_end_ratio": round(dead_ratio, 4),
                    "connected": bool(check["connected"]),
                },
            })
        except ValueError as exc:
            result["error"] = str(exc)
        return result
