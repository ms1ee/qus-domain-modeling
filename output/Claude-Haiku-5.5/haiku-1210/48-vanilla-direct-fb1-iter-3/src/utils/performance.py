"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import Cell, bfs_distances, count_open_neighbors, to_cell
from config import (
    DEFAULT_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    EXPERT_LABEL,
    MAX_ITERATIONS,
    PATH_VALUE,
)
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
    SPACE_COMPLEXITY = {
        "dfs": "O(V): stack, visited matrix and parent map",
        "bfs": "O(V): queue, visited matrix and parent map",
        "astar": "O(V): priority queue, g-cost map, closed set and parent map",
    }
    COMPLEXITY_WEIGHTS = {"path_length": 1.0, "branch_points": 2.0, "dead_ends": 1.5}

    def __init__(self, path_finder: Optional[PathFinder] = None, validator: Optional[MazeValidator] = None) -> None:
        self._finder = path_finder or PathFinder()
        self._validator = validator or MazeValidator()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Any = None,
        iterations: Any = None,
    ) -> Dict[str, Any]:
        """Benchmark the given algorithms on one maze.

        Returns a dict with keys: success, error, iterations, results (per algorithm
        time/explored-node/path-length/memory statistics), time_comparison,
        explored_comparison, path_length_comparison, fastest_algorithm,
        fewest_explored_algorithm, shortest_path_algorithms, report (text),
        recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if iterations is None:
            iterations = DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure(f"iterations must be a positive integer, got {iterations!r}")
        if iterations > MAX_ITERATIONS:
            return self._failure(f"iterations must not exceed {MAX_ITERATIONS}, got {iterations}")
        iterations = int(iterations)

        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._failure("algorithms must be a non-empty list of algorithm names")

        errors = self._validator.check_matrix_format(maze_matrix)
        if errors:
            return self._failure("invalid maze matrix: " + "; ".join(errors))

        start = to_cell(start_point)
        end = to_cell(end_point)
        if start is None or end is None:
            return self._failure("start_point and end_point must be [row, column] pairs of integers")

        names: List[str] = []
        try:
            for algorithm in algorithms:
                name = PathFinder.normalize_algorithm(algorithm)
                if name not in names:
                    names.append(name)
        except ValueError as exc:
            return self._failure(str(exc))

        results: Dict[str, Dict[str, Any]] = {}
        for name in names:
            entry = self._measure(name, maze_matrix, start, end, iterations)
            if entry.get("error"):
                return self._failure(entry["error"])
            results[name] = entry

        comparison = self._compare(results)
        recommendations = self._recommend(results)
        report_text = self._format_report(results, comparison, iterations)
        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "shape": list(maze_matrix.shape),
            "results": results,
            "time_comparison": comparison["time_comparison"],
            "explored_comparison": comparison["explored_comparison"],
            "path_length_comparison": comparison["path_length_comparison"],
            "fastest_algorithm": comparison["fastest_algorithm"],
            "fewest_explored_algorithm": comparison["fewest_explored_algorithm"],
            "shortest_path_algorithms": comparison["shortest_path_algorithms"],
            "report": report_text,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Evaluate the complexity of a maze.

        Path length is the number of cells on the shortest start-to-end path
        (the farthest reachable cell from start when end_point is omitted).
        Branch points are open cells with 3 or more open neighbours; dead ends
        are open cells with exactly one open neighbour.
        complexity_score = w_path*path_length + w_branch*branch_points + w_dead*dead_ends.
        """
        failure = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "statistics": {},
        }
        errors = self._validator.check_matrix_format(maze_matrix)
        if errors:
            failure["error"] = "invalid maze matrix: " + "; ".join(errors)
            return failure

        open_mask = maze_matrix == PATH_VALUE
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            failure["error"] = "maze has no open path cells"
            return failure

        if start_point is None:
            first = np.argwhere(open_mask)[0]
            start: Optional[Cell] = (int(first[0]), int(first[1]))
        else:
            start = to_cell(start_point)
            if start is None or not self._is_open(maze_matrix, start):
                failure["error"] = "start_point must be an open [row, column] cell inside the maze"
                return failure

        dist = bfs_distances(maze_matrix, start)
        if end_point is None:
            end: Optional[Cell] = max(dist, key=dist.get)
            reachable = True
            path_steps = dist[end]
        else:
            end = to_cell(end_point)
            if end is None or not self._is_open(maze_matrix, end):
                failure["error"] = "end_point must be an open [row, column] cell inside the maze"
                return failure
            reachable = end in dist
            path_steps = dist[end] if reachable else 0
        path_length = path_steps + 1 if reachable else 0

        branch_points = 0
        dead_ends = 0
        for r, c in zip(*np.nonzero(open_mask)):
            neighbours = count_open_neighbors(maze_matrix, (int(r), int(c)))
            if neighbours >= 3:
                branch_points += 1
            elif neighbours == 1:
                dead_ends += 1

        weights = self.COMPLEXITY_WEIGHTS
        score = round(
            weights["path_length"] * path_length
            + weights["branch_points"] * branch_points
            + weights["dead_ends"] * dead_ends,
            2,
        )
        total_cells = int(maze_matrix.size)
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty_level": self._difficulty(score),
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "total_cells": total_cells,
                "wall_ratio": round(1.0 - open_cells / total_cells, 4),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "reachable": reachable,
            },
        }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "shape": None,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_algorithms": [],
            "report": "",
            "recommendations": [],
        }

    @staticmethod
    def _is_open(maze: np.ndarray, cell: Cell) -> bool:
        r, c = cell
        h, w = maze.shape
        return 0 <= r < h and 0 <= c < w and maze[r, c] == PATH_VALUE

    @staticmethod
    def _difficulty(score: float) -> str:
        for limit, label in DIFFICULTY_LEVELS:
            if score < limit:
                return label
        return EXPERT_LABEL

    def _measure(self, name: str, maze: np.ndarray, start: Cell, end: Cell, iterations: int) -> Dict[str, Any]:
        times: List[float] = []
        last: Optional[Dict[str, Any]] = None
        for _ in range(iterations):
            res = self._finder.solve(name, maze, list(start), list(end))
            if res.get("error"):
                return {"error": res["error"]}
            times.append(res["search_time"])
            last = res

        tracing_before = tracemalloc.is_tracing()
        if not tracing_before:
            tracemalloc.start()
        tracemalloc.reset_peak()
        baseline, _ = tracemalloc.get_traced_memory()
        self._finder.solve(name, maze, list(start), list(end))
        _, peak = tracemalloc.get_traced_memory()
        if not tracing_before:
            tracemalloc.stop()

        return {
            "display_name": self.DISPLAY_NAMES[name],
            "found_solution": bool(last["found_solution"]),
            "avg_search_time": statistics.mean(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "std_search_time": statistics.pstdev(times),
            "explored_nodes_count": int(last["explored_nodes_count"]),
            "path_length": int(last["path_length"]),
            "peak_memory_bytes": max(0, int(peak - baseline)),
            "space_complexity": self.SPACE_COMPLEXITY[name],
        }

    def _compare(self, results: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        found = [n for n, e in results.items() if e["found_solution"]]
        comparison: Dict[str, Any] = {
            "time_comparison": {n: e["avg_search_time"] for n, e in results.items()},
            "explored_comparison": {n: e["explored_nodes_count"] for n, e in results.items()},
            "path_length_comparison": {n: e["path_length"] for n, e in results.items()},
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_algorithms": [],
        }
        if found:
            comparison["fastest_algorithm"] = min(found, key=lambda n: results[n]["avg_search_time"])
            comparison["fewest_explored_algorithm"] = min(found, key=lambda n: results[n]["explored_nodes_count"])
            shortest = min(results[n]["path_length"] for n in found)
            comparison["shortest_path_length"] = shortest
            comparison["shortest_path_algorithms"] = [n for n in found if results[n]["path_length"] == shortest]
        return comparison

    def _recommend(self, results: Dict[str, Dict[str, Any]]) -> List[str]:
        found = [n for n, e in results.items() if e["found_solution"]]
        if not found:
            return ["No algorithm found a path between the start and end points; check maze connectivity."]

        recs: List[str] = []
        shortest = min(results[n]["path_length"] for n in found)
        display = self.DISPLAY_NAMES

        if "bfs" in found:
            recs.append(
                "BFS guarantees the shortest path; use it when optimal path length matters "
                "in multi-path mazes."
            )
        if "astar" in found:
            recs.append(
                f"A* also returns an optimal path (length {shortest} cells) and is guided by a "
                "heuristic, so it suits large or complex mazes."
            )
            if "bfs" in found:
                b = results["bfs"]["explored_nodes_count"]
                a = results["astar"]["explored_nodes_count"]
                if b > 0:
                    ratio = a / b
                    if ratio <= 0.8:
                        recs.append(
                            f"A* explored {ratio * 100:.1f}% of the nodes BFS explored, "
                            "so A* is clearly more efficient on this maze."
                        )
                    else:
                        recs.append(
                            f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; "
                            "the difference is small, so either optimal algorithm is suitable."
                        )
        if "dfs" in found:
            d_len = results["dfs"]["path_length"]
            if shortest > 0 and d_len > shortest:
                pct = (d_len - shortest) / shortest * 100.0
                recs.append(
                    f"DFS path is {pct:.1f}% longer than the shortest path; use DFS when any valid "
                    "path is acceptable and memory is limited."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but this is not guaranteed in general; "
                    "use BFS or A* when optimality is required."
                )
            min_peak = min(results[n]["peak_memory_bytes"] for n in found)
            if results["dfs"]["peak_memory_bytes"] <= min_peak:
                recs.append("DFS used the least memory among the tested algorithms.")

        fastest = min(found, key=lambda n: results[n]["avg_search_time"])
        recs.append(f"Fastest measured algorithm on this maze: {display[fastest]}.")
        return recs

    def _format_report(self, results: Dict[str, Dict[str, Any]], comparison: Dict[str, Any], iterations: int) -> str:
        lines = [
            f"Algorithm performance comparison ({iterations} iteration(s))",
            "-" * 92,
            f"{'Algorithm':<10}{'Found':<8}{'Avg time (s)':<16}{'Std (s)':<14}"
            f"{'Explored':<12}{'Path len':<10}{'Peak mem (KB)':<14}",
        ]
        for name, e in results.items():
            lines.append(
                f"{e['display_name']:<10}{str(e['found_solution']):<8}{e['avg_search_time']:<16.6f}"
                f"{e['std_search_time']:<14.6f}{e['explored_nodes_count']:<12}{e['path_length']:<10}"
                f"{e['peak_memory_bytes'] / 1024.0:<14.2f}"
            )
        lines.append("-" * 92)
        lines.append("Space complexity:")
        for name, e in results.items():
            lines.append(f"  {e['display_name']}: {e['space_complexity']}")
        if comparison["fastest_algorithm"]:
            lines.append(f"Fastest: {self.DISPLAY_NAMES[comparison['fastest_algorithm']]}")
            lines.append(f"Fewest explored nodes: {self.DISPLAY_NAMES[comparison['fewest_explored_algorithm']]}")
            lines.append(
                "Shortest path: "
                + ", ".join(self.DISPLAY_NAMES[n] for n in comparison["shortest_path_algorithms"])
            )
        return "\n".join(lines)
