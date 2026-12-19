"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import bfs_distances, check_maze_matrix, check_point_on_path, iter_neighbors, prepare_search, to_point
from config import (
    DEFAULT_COMPARE_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder

_ALIASES = {"a*": "astar"}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    TIME_COMPLEXITY = {
        "dfs": "O(V + E)",
        "bfs": "O(V + E)",
        "astar": "O(E log V) worst case",
    }
    SPACE_COMPLEXITY = {
        "dfs": "O(V): visited set plus the current-path stack",
        "bfs": "O(V): visited/parent maps plus the frontier queue",
        "astar": "O(V): g-score, parent and closed maps plus the open heap",
    }

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Benchmark the given algorithms and return a report with recommendations."""
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "results": {},
            "report": "",
            "recommendations": [],
        }
        try:
            names = self._normalize_algorithms(algorithms)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)

            results: Dict[str, Dict[str, Any]] = {}
            for name in names:
                times: List[float] = []
                explored: List[int] = []
                last = None
                for _ in range(int(iterations)):
                    last = self._finder.solve(name, maze, start, end)
                    if last["error"]:
                        raise ValueError(last["error"])
                    times.append(last["search_time"])
                    explored.append(last["explored_nodes_count"])
                results[name] = {
                    "found_solution": last["found_solution"],
                    "path_length": last["path_length"],
                    "avg_search_time": statistics.mean(times),
                    "min_search_time": min(times),
                    "max_search_time": max(times),
                    "avg_explored_nodes": statistics.mean(explored),
                    "peak_memory_bytes": self._peak_memory(name, maze, start, end),
                    "time_complexity": self.TIME_COMPLEXITY[name],
                    "space_complexity": self.SPACE_COMPLEXITY[name],
                }

            result.update(
                success=True,
                results=results,
                report=self._format_report(results, int(iterations)),
                recommendations=self._recommend(results),
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Score maze complexity from path length relative to open cells.

        Branch points and dead ends are reported in the statistics but are not
        part of the score, which makes the score comparable across sizes.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
        }
        try:
            maze = check_maze_matrix(maze_matrix)
            is_open = maze == PATH_VALUE
            open_cells = int(is_open.sum())
            if open_cells == 0:
                raise ValueError("maze contains no path cells")

            if start_point is None:
                first = np.argwhere(is_open)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = to_point(start_point, "start_point")
                check_point_on_path(maze, start, "start_point")

            if end_point is None:
                dist = bfs_distances(maze, start)
                end = max(dist.items(), key=lambda kv: kv[1])[0]
            else:
                end = to_point(end_point, "end_point")
                check_point_on_path(maze, end, "end_point")

            solution = BFSSolver().solve(maze, start, end)
            if not solution["found_solution"]:
                raise ValueError("end point is not reachable from start point")
            path_length = solution["path_length"]

            branch_points = 0
            dead_ends = 0
            for r, c in np.argwhere(is_open):
                node = (int(r), int(c))
                degree = sum(1 for nb in iter_neighbors(node, maze.shape) if is_open[nb])
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = round(100.0 * path_length / open_cells, 2)
            difficulty = "easy"
            for threshold, label in DIFFICULTY_THRESHOLDS:
                if score >= threshold:
                    difficulty = label
                    break

            result.update(
                success=True,
                complexity_score=score,
                difficulty=difficulty,
                statistics={
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_cells,
                    "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "start_point": [start[0], start[1]],
                    "end_point": [end[0], end[1]],
                },
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    @staticmethod
    def _normalize_algorithms(algorithms) -> List[str]:
        if algorithms is None:
            algorithms = list(DEFAULT_COMPARE_ALGORITHMS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        names: List[str] = []
        for algo in list(algorithms):
            if not isinstance(algo, str):
                raise ValueError("algorithm names must be strings")
            name = _ALIASES.get(algo.lower().strip(), algo.lower().strip())
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm {algo!r}")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be given")
        return names

    def _peak_memory(self, name, maze, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            before, _ = tracemalloc.get_traced_memory()
            self._finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
            return int(max(0, peak - before))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _format_report(results: Dict[str, Dict[str, Any]], iterations: int) -> str:
        lines = [
            f"Algorithm performance comparison ({iterations} iteration(s))",
            "-" * 78,
            f"{'algorithm':<10}{'avg time (s)':>16}{'explored':>12}{'path len':>10}{'peak mem (B)':>16}  found",
        ]
        for name, data in results.items():
            lines.append(
                f"{name:<10}{data['avg_search_time']:>16.6f}{data['avg_explored_nodes']:>12.1f}"
                f"{data['path_length']:>10}{data['peak_memory_bytes']:>16}  {data['found_solution']}"
            )
        lines.append("-" * 78)
        lines.append("Complexity:")
        for name, data in results.items():
            lines.append(f"  {name}: time {data['time_complexity']}, space {data['space_complexity']}")
        return "\n".join(lines)

    @staticmethod
    def _recommend(results: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        found = {name: data for name, data in results.items() if data["found_solution"]}
        if not found:
            return ["No algorithm found a path between the start and end points; check maze connectivity."]

        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recs.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({found[fastest]['avg_search_time']:.6f} s) on this maze."
        )

        shortest = min(data["path_length"] for data in found.values())
        optimal = [n for n, d in found.items() if d["path_length"] == shortest]
        recs.append(
            f"Shortest path length found: {shortest} cells (optimal: {', '.join(o.upper() for o in optimal)}). "
            "BFS and A* guarantee the shortest path; use them when minimal length matters."
        )

        if "bfs" in found and "astar" in found and found["bfs"]["avg_explored_nodes"] > 0:
            ratio = found["astar"]["avg_explored_nodes"] / found["bfs"]["avg_explored_nodes"]
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored while returning an optimal path; "
                    "prefer A* for larger or more complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored here; the heuristic gave little benefit, "
                    "so BFS is an equally good choice for this maze."
                )

        if "dfs" in found:
            if found["dfs"]["path_length"] > shortest:
                recs.append(
                    f"DFS returned a path of length {found['dfs']['path_length']} versus the optimal {shortest}; "
                    "use DFS only when any valid path is acceptable, such as single-path or memory-constrained tasks."
                )
            else:
                recs.append(
                    "DFS found an optimal-length path on this maze, but this is not guaranteed in general."
                )

        least_mem = min(found, key=lambda n: found[n]["peak_memory_bytes"])
        recs.append(
            f"{least_mem.upper()} used the least peak memory ({found[least_mem]['peak_memory_bytes']} bytes), "
            "so it suits memory-constrained use."
        )
        return recs
