"""Performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms import bfs_solver
from algorithms.grid import check_maze_matrix, normalize_point, open_degree
from config import (
    COMPLEXITY_WEIGHTS,
    DIFFICULTY_THRESHOLDS,
    MAX_ITERATIONS,
    PATH_VALUE,
    SPACE_COMPLEXITY,
    SUPPORTED_SOLVERS,
    TIME_COMPLEXITY,
)
from path_finder import PathFinder, normalize_algorithm_name


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=1):
        """Benchmark several algorithms on the same maze.

        Returns:
            dict with success, error, algorithms (per-algorithm statistics),
            comparison (summary), recommendations (list of str).
        """
        try:
            grid = check_maze_matrix(maze_matrix)
            start = normalize_point(start_point, grid.shape, "start_point")
            end = normalize_point(end_point, grid.shape, "end_point")
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        stats = {}
        for name in names:
            times = []
            last = None
            for _ in range(runs):
                last = self._finder.solve(name, grid, start, end)
                if last["error"]:
                    return self._failure(f"{name}: {last['error']}")
                times.append(last["search_time"])

            # Peak memory measured in a separate run so tracing overhead
            # does not distort the timing statistics.
            started_here = not tracemalloc.is_tracing()
            if started_here:
                tracemalloc.start()
            tracemalloc.reset_peak()
            self._finder.solve(name, grid, start, end)
            _, peak = tracemalloc.get_traced_memory()
            if started_here:
                tracemalloc.stop()

            stats[name] = {
                "found_solution": last["found_solution"],
                "time_mean_s": statistics.mean(times),
                "time_min_s": min(times),
                "time_stdev_s": statistics.pstdev(times),
                "explored_nodes": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "peak_memory_bytes": int(peak),
                "time_complexity": TIME_COMPLEXITY[name],
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        comparison = self._summarize(stats)
        return {
            "success": True,
            "error": None,
            "start_point": start,
            "end_point": end,
            "iterations": runs,
            "algorithms": stats,
            "comparison": comparison,
            "recommendations": self._build_recommendations(stats),
        }

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithms": {},
            "comparison": {},
            "recommendations": [],
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            name = normalize_algorithm_name(algo)
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm '{algo}'")
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1 or iterations > MAX_ITERATIONS:
            raise ValueError(f"iterations must be between 1 and {MAX_ITERATIONS}")
        return int(iterations)

    @staticmethod
    def _summarize(stats):
        found = {k: v for k, v in stats.items() if v["found_solution"]}
        summary = {
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "lowest_memory_algorithm": None,
            "shortest_path_length": None,
            "shortest_path_algorithms": [],
        }
        if not found:
            return summary
        summary["fastest_algorithm"] = min(found, key=lambda a: found[a]["time_mean_s"])
        summary["fewest_explored_algorithm"] = min(
            found, key=lambda a: found[a]["explored_nodes"]
        )
        summary["lowest_memory_algorithm"] = min(
            found, key=lambda a: found[a]["peak_memory_bytes"]
        )
        shortest = min(v["path_length"] for v in found.values())
        summary["shortest_path_length"] = shortest
        summary["shortest_path_algorithms"] = [
            a for a, v in found.items() if v["path_length"] == shortest
        ]
        return summary

    @staticmethod
    def _build_recommendations(stats):
        recs = []
        found = {k: v for k, v in stats.items() if v["found_solution"]}
        if not found:
            recs.append(
                "No algorithm found a path between start and end; verify the maze "
                "connectivity before choosing an algorithm."
            )
            return recs

        fastest = min(found, key=lambda a: found[a]["time_mean_s"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({found[fastest]['time_mean_s']:.6f}s) on this maze."
        )

        shortest = min(v["path_length"] for v in found.values())
        shortest_algos = [a for a, v in found.items() if v["path_length"] == shortest]
        names = ", ".join(a.upper() for a in shortest_algos)
        recs.append(
            f"The shortest path has {shortest} cells, found by {names}. BFS and A* "
            "guarantee this optimal length; prefer them when path optimality matters, "
            "and BFS in particular for multi-path mazes."
        )

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            dfs_len = found["dfs"]["path_length"]
            extra = (dfs_len - shortest) / shortest * 100.0
            recs.append(
                f"DFS produced a walk of {dfs_len} cells, {extra:.1f}% longer than the "
                "optimal path; use DFS only when any valid route is acceptable and "
                "memory is tight."
            )

        if "bfs" in found and "astar" in found:
            bfs_exp = found["bfs"]["explored_nodes"]
            astar_exp = found["astar"]["explored_nodes"]
            if bfs_exp > 0 and astar_exp < bfs_exp:
                reduction = (1.0 - astar_exp / bfs_exp) * 100.0
                recs.append(
                    f"A* explored {astar_exp} nodes versus {bfs_exp} for BFS "
                    f"({reduction:.1f}% fewer) with the same optimal length; prefer A* "
                    "for larger or more complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {astar_exp} nodes versus {bfs_exp} for BFS on this maze; "
                    "for small or simple mazes BFS is sufficient."
                )

        fewest = min(found, key=lambda a: found[a]["explored_nodes"])
        recs.append(
            f"{fewest.upper()} explored the fewest nodes "
            f"({found[fewest]['explored_nodes']})."
        )

        if len(found) > 1:
            lowest_mem = min(found, key=lambda a: found[a]["peak_memory_bytes"])
            recs.append(
                f"{lowest_mem.upper()} used the least peak memory "
                f"({found[lowest_mem]['peak_memory_bytes']} bytes); choose it when memory "
                "is constrained."
            )
        return recs

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        The score is the share of open cells lying on the solution path
        (weighted) plus the density of branch points (weighted). Branch points
        are open cells with 3 or more open neighbours; dead ends are open cells
        with exactly one open neighbour, excluding start and end.

        Returns:
            dict with success, error, complexity_score, difficulty_level,
            statistics (path_length, branch_points, dead_ends, open_cells,
            path_ratio), start_point, end_point.
        """
        try:
            grid = check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(str(exc))

        open_positions = np.argwhere(grid == PATH_VALUE)
        open_cells = int(len(open_positions))
        if open_cells == 0:
            return self._complexity_failure("maze has no path cells")

        try:
            if start_point is None:
                start = [int(open_positions[0][0]), int(open_positions[0][1])]
            else:
                start = normalize_point(start_point, grid.shape, "start_point")
            if end_point is None:
                end = [int(open_positions[-1][0]), int(open_positions[-1][1])]
            else:
                end = normalize_point(end_point, grid.shape, "end_point")
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(str(exc))

        solution = bfs_solver.solve(grid, start, end)
        path_length = solution["path_length"] if solution["found_solution"] else 0

        branch_points = 0
        dead_ends = 0
        end_pair = (end[0], end[1])
        start_pair = (start[0], start[1])
        for row, col in open_positions:
            degree = open_degree(grid, int(row), int(col))
            if degree >= 3:
                branch_points += 1
            elif degree == 1 and (int(row), int(col)) not in (start_pair, end_pair):
                dead_ends += 1

        path_ratio = min(1.0, path_length / open_cells)
        branch_density = branch_points / open_cells
        weights = COMPLEXITY_WEIGHTS
        score = 100.0 * (
            weights["path_ratio"] * path_ratio
            + weights["branch_density"]
            * min(1.0, weights["branch_density_scale"] * branch_density)
        )
        score = round(score, 2)

        difficulty = DIFFICULTY_THRESHOLDS[-1][1]
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score >= threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "path_ratio": round(path_ratio, 4),
                "solvable": bool(solution["found_solution"]),
            },
            "start_point": start,
            "end_point": end,
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty_level": None,
            "statistics": {},
            "start_point": None,
            "end_point": None,
        }
