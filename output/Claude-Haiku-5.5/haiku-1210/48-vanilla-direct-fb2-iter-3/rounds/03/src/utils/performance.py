"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.bfs_solver import solve_bfs
from algorithms.common import check_search_inputs, open_neighbors
from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_COMPARISON_ALGORITHMS,
    DEFAULT_ITERATIONS,
    get_difficulty_level,
    normalize_algorithm_name,
)
from maze_validator import check_maze_format
from path_finder import PathFinder


DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}

# Open-cell count above which a maze is treated as large / complex.
LARGE_MAZE_OPEN_CELLS = 200


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    SPACE_COMPLEXITY = {
        "dfs": "O(V) worst case for the visited matrix; the stack holds only the current path (O(depth))",
        "bfs": "O(V) for the queue, visited set and parent map",
        "astar": "O(V) for the open heap, g-score map and parent map",
    }

    def __init__(self, pathfinder=None):
        self.pathfinder = pathfinder or PathFinder()

    @staticmethod
    def _empty_comparison():
        return {
            "success": False,
            "error": None,
            "results": {},
            "comparison": {},
            "performance_report": "",
            "recommendations": [],
            "recommended_algorithm": None,
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run the named algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: maze matrix (0 = path, 1 = wall).
            start_point, end_point: ``[row, col]`` coordinates.
            algorithms: list of ``"dfs"``, ``"bfs"``, ``"astar"`` (aliases such as
                ``"DFS"``, ``"BFS"``, ``"A*"`` are accepted); default all three.
            iterations: number of timed repetitions per algorithm (>= 1).

        Returns:
            dict with ``success``, ``error``, ``results`` (per algorithm:
            timing statistics, explored nodes, path length, peak memory),
            ``comparison``, ``performance_report`` (text), ``recommendations``
            (list of str) and ``recommended_algorithm`` (display name or None).
        """
        result = self._empty_comparison()
        try:
            if algorithms is None:
                algorithms = list(DEFAULT_COMPARISON_ALGORITHMS)
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise TypeError("algorithms must be a non-empty list of algorithm names")
            names = []
            for algo in algorithms:
                canonical = normalize_algorithm_name(algo)
                if canonical is None:
                    raise ValueError(
                        f"unsupported algorithm {algo!r}; choose from DFS, BFS, A* "
                        "(lowercase 'dfs', 'bfs', 'astar' also accepted)"
                    )
                if canonical not in names:
                    names.append(canonical)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            result["recommendations"] = [
                f"Comparison could not be run ({exc}); fix the inputs and retry. "
                "Use BFS when the shortest path is required and A* for large or complex mazes."
            ]
            return result

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                last = self.pathfinder.solve(name, maze, list(start), list(end))
                if not last["success"]:
                    result["error"] = last["error"]
                    result["recommendations"] = [
                        f"Comparison failed for {DISPLAY_NAMES[name]}: {last['error']}"
                    ]
                    return result
                times.append(last["search_time"])
            results[name] = {
                "found_solution": last["found_solution"],
                "average_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "explored_nodes": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "peak_memory_bytes": self._peak_memory(name, maze, start, end),
                "space_complexity": self.SPACE_COMPLEXITY[name],
                "iterations": int(iterations),
            }

        open_cells = int(np.count_nonzero(maze == 0))
        comparison = self._build_comparison(results)
        recommendations, recommended = self._build_recommendations(results, open_cells)
        report = self._format_report(results, comparison, recommendations)
        result.update(
            success=True,
            results=results,
            comparison=comparison,
            performance_report=report,
            recommendations=recommendations,
            recommended_algorithm=recommended,
        )
        return result

    def _peak_memory(self, name, maze, start, end):
        """Peak extra memory (bytes) allocated during one solver run."""
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            baseline, _ = tracemalloc.get_traced_memory()
            tracemalloc.reset_peak()
            self.pathfinder.solve(name, maze, list(start), list(end))
            _, peak = tracemalloc.get_traced_memory()
            return int(max(peak - baseline, 0))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _build_comparison(results):
        found = {name: res for name, res in results.items() if res["found_solution"]}
        shortest = min((res["path_length"] for res in found.values()), default=None)
        return {
            "fastest_algorithm": min(results, key=lambda n: results[n]["average_time"]),
            "fewest_explored_algorithm": min(results, key=lambda n: results[n]["explored_nodes"]),
            "shortest_path_length": shortest,
            "shortest_path_algorithms": [
                n for n, res in found.items() if res["path_length"] == shortest
            ],
        }

    @staticmethod
    def _build_recommendations(results, open_cells):
        """Produce data-driven recommendations aligned with algorithm characteristics.

        Returns ``(recommendations, recommended_display_name_or_None)``.
        """
        recs = []
        found = {name: res for name, res in results.items() if res["found_solution"]}
        shortest = min((res["path_length"] for res in found.values()), default=None)

        if open_cells >= LARGE_MAZE_OPEN_CELLS:
            recs.append(
                f"Large, complex maze ({open_cells} open cells): A* is recommended because "
                "its heuristic search explores far fewer nodes than uninformed search."
            )
        else:
            recs.append(
                f"Small maze ({open_cells} open cells): all algorithms are fast; choose BFS "
                "for guaranteed shortest paths or DFS for minimal memory use."
            )

        if not found:
            recs.append(
                "No compared algorithm found a path; verify that the start and end "
                "points are connected in the maze."
            )

        if "dfs" in results:
            res = results["dfs"]
            line = "DFS: suitable for single-path scenarios with relatively low memory usage"
            if res["found_solution"]:
                line += f"; it found a path of length {res['path_length']}"
                if shortest is not None and res["path_length"] > shortest:
                    line += (
                        f", {res['path_length'] - shortest} steps longer than the shortest path, "
                        "so it does not guarantee optimality"
                    )
                else:
                    line += " (optimality is not guaranteed in general)"
            else:
                line += "; it did not find a path in this maze"
            recs.append(line + ".")

        if "bfs" in results:
            res = results["bfs"]
            line = "BFS: guarantees the shortest path, best for multi-path mazes where path optimality matters"
            if res["found_solution"]:
                line += f"; shortest path length {res['path_length']} with {res['explored_nodes']} nodes explored"
            else:
                line += "; it did not find a path in this maze"
            recs.append(line + ".")

        if "astar" in results:
            res = results["astar"]
            line = "A*: finds an optimal path with heuristic guidance, best suited for large or complex mazes"
            if res["found_solution"]:
                line += f"; optimal path length {res['path_length']} with {res['explored_nodes']} nodes explored"
                bfs_res = results.get("bfs")
                if bfs_res and bfs_res["found_solution"] and bfs_res["explored_nodes"] > 0:
                    ratio = 100.0 * res["explored_nodes"] / bfs_res["explored_nodes"]
                    line += f" ({ratio:.0f}% of BFS's explored nodes)"
            else:
                line += "; it did not find a path in this maze"
            recs.append(line + ".")

        recommended = None
        if found:
            fastest = min(found, key=lambda n: found[n]["average_time"])
            fewest = min(found, key=lambda n: found[n]["explored_nodes"])
            recs.append(
                f"Fastest average search time: {DISPLAY_NAMES[fastest]} "
                f"({found[fastest]['average_time']:.6f} s)."
            )
            recs.append(
                f"Fewest nodes explored: {DISPLAY_NAMES[fewest]} "
                f"({found[fewest]['explored_nodes']} nodes)."
            )

            if "astar" in found and ("bfs" not in found or found["astar"]["explored_nodes"] <= found["bfs"]["explored_nodes"]):
                recommended = "A*"
                reason = "it returns an optimal path while exploring the fewest nodes among optimal solvers"
            elif "bfs" in found:
                recommended = "BFS"
                reason = "it guarantees the shortest path"
            else:
                recommended = "DFS"
                reason = "it is the only compared algorithm that found a path"
            recs.append(f"Recommended overall algorithm: {recommended}, because {reason}.")

        return recs, recommended

    @staticmethod
    def _format_report(results, comparison, recommendations):
        lines = ["Algorithm performance comparison", "=" * 32]
        header = f"{'algorithm':<10}{'avg_time(s)':>14}{'explored':>12}{'path_len':>10}{'found':>8}{'peak_mem(B)':>14}"
        lines.append(header)
        for name, res in results.items():
            lines.append(
                f"{DISPLAY_NAMES[name]:<10}{res['average_time']:>14.6f}{res['explored_nodes']:>12}"
                f"{res['path_length']:>10}{str(res['found_solution']):>8}"
                f"{res['peak_memory_bytes']:>14}"
            )
        lines.append("")
        lines.append(f"Fastest: {DISPLAY_NAMES[comparison['fastest_algorithm']]}")
        lines.append(f"Fewest explored: {DISPLAY_NAMES[comparison['fewest_explored_algorithm']]}")
        lines.append(f"Shortest path length: {comparison['shortest_path_length']}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The start is the first open cell in row-major order and the end is the
        last one (for generated mazes these are the top-left and bottom-right
        cells). The score is a weighted sum of the shortest path length, the
        number of branch points (open cells with >= 3 open neighbours) and the
        number of dead ends (open cells with exactly 1 open neighbour).

        Returns a dict with ``success``, ``error``, ``complexity_score``,
        ``difficulty_level`` and ``statistics``.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "statistics": {},
        }
        errors = check_maze_format(maze_matrix)
        if errors:
            result["error"] = "; ".join(errors)
            return result
        open_positions = np.argwhere(maze_matrix == 0)
        if open_positions.size == 0:
            result["error"] = "maze contains no open cells"
            return result

        start = (int(open_positions[0][0]), int(open_positions[0][1]))
        end = (int(open_positions[-1][0]), int(open_positions[-1][1]))
        path_length = 0
        try:
            solved = solve_bfs(maze_matrix, list(start), list(end))
            path_length = solved["path_length"] if solved["found_solution"] else 0
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        branch_points = 0
        dead_ends = 0
        for row, col in open_positions:
            degree = sum(1 for _ in open_neighbors(maze_matrix, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        weights = COMPLEXITY_WEIGHTS
        score = round(
            weights["path_length"] * path_length
            + weights["branch_points"] * branch_points
            + weights["dead_ends"] * dead_ends,
            2,
        )
        result.update(
            success=True,
            complexity_score=float(score),
            difficulty_level=get_difficulty_level(score),
            statistics={
                "shape": list(maze_matrix.shape),
                "open_cells": int(open_positions.shape[0]),
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "start_point": list(start),
                "end_point": list(end),
            },
        )
        return result
