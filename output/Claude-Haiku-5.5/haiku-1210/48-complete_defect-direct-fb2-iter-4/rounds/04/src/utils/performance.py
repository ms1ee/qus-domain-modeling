"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

import statistics
import time

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_point,
    check_search_inputs,
    coerce_maze,
    open_neighbors,
)
from config import DEFAULT_COMPARE_ALGORITHMS, DIFFICULTY_LEVELS, MAX_ITERATIONS, PASSAGE, SUPPORTED_SOLVERS
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares solver performance and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=5):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: maze matrix.
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of "dfs", "bfs", "astar"; default all three.
            iterations: number of timed repetitions per algorithm (>= 1).

        Returns:
            dict with keys success, error, results (per-algorithm statistics),
            comparison (fastest / fewest explored / shortest path),
            recommendations (list[str]) and report (formatted text).
        """
        empty = {"results": {}, "comparison": {}, "recommendations": [], "report": ""}
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
            algos = self._normalize_algorithms(algorithms)
            iterations = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), **empty}

        results = {}
        for algo in algos:
            times, explored, lengths, founds = [], [], [], []
            for _ in range(iterations):
                run = self._finder.solve(algo, maze, list(start), list(end))
                if run["error"] is not None:
                    return {"success": False, "error": run["error"], **empty}
                times.append(run["search_time"])
                explored.append(run["explored_nodes_count"])
                lengths.append(run["path_length"])
                founds.append(run["found_solution"])
            results[algo] = {
                "found_solution": all(founds),
                "avg_search_time": float(statistics.mean(times)),
                "min_search_time": float(min(times)),
                "std_search_time": float(statistics.pstdev(times)),
                "explored_nodes": int(round(statistics.mean(explored))),
                "path_length": int(lengths[0]),
                "iterations": iterations,
            }

        comparison = self._build_comparison(results)
        recommendations = self._build_recommendations(results)
        report = self._format_report(results, recommendations)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        If start_point is omitted the first passage (row-major) is used. If
        end_point is omitted the passage farthest from the start is used.

        Returns:
            dict with keys success, error, complexity_score (0-100), difficulty,
            start_point, end_point and statistics (path_length, branch_points,
            dead_ends, open_cells, total_cells).
        """
        try:
            maze = coerce_maze(maze_matrix)
            open_count = int(np.count_nonzero(maze == PASSAGE))
            if open_count == 0:
                raise ValueError("maze contains no passable cells")

            if start_point is None:
                first = np.argwhere(maze == PASSAGE)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = check_point(maze, start_point, "start_point")

            dist = bfs_distances(maze, start)
            if end_point is None:
                end = max(dist, key=lambda p: (dist[p], -p[0], -p[1]))
            else:
                end = check_point(maze, end_point, "end_point")
                if end not in dist:
                    raise ValueError("end_point is not reachable from start_point")

            path_length = dist[end] + 1
            branch_points = 0
            dead_ends = 0
            for cell in np.argwhere(maze == PASSAGE):
                p = (int(cell[0]), int(cell[1]))
                degree = len(open_neighbors(maze, p))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            path_ratio = path_length / open_count
            branch_ratio = branch_points / open_count
            dead_ratio = dead_ends / open_count
            score = 100.0 * (
                0.5 * min(1.0, path_ratio * 4.0)
                + 0.25 * min(1.0, branch_ratio * 4.0)
                + 0.25 * min(1.0, dead_ratio * 2.0)
            )
            score = round(score, 2)
            difficulty = self._difficulty(score)
            return {
                "success": True,
                "error": None,
                "complexity_score": score,
                "difficulty": difficulty,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "statistics": {
                    "path_length": int(path_length),
                    "branch_points": int(branch_points),
                    "dead_ends": int(dead_ends),
                    "open_cells": open_count,
                    "total_cells": int(maze.size),
                },
            }
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": None,
                "difficulty": None,
                "start_point": None,
                "end_point": None,
                "statistics": {},
            }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(DEFAULT_COMPARE_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            raise ValueError("algorithms must be a non-empty list of 'dfs', 'bfs' or 'astar'")
        result = []
        for algo in algorithms:
            if not isinstance(algo, str):
                raise TypeError(f"algorithm names must be strings, got {type(algo).__name__}")
            name = algo.strip().lower()
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm '{algo}'; choose from {list(SUPPORTED_SOLVERS)}")
            if name not in result:
                result.append(name)
        return result

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError(f"iterations must be an integer, got {type(iterations).__name__}")
        iterations = int(iterations)
        if iterations < 1 or iterations > MAX_ITERATIONS:
            raise ValueError(f"iterations must be between 1 and {MAX_ITERATIONS}, got {iterations}")
        return iterations

    @staticmethod
    def _build_comparison(results):
        found = {a: r for a, r in results.items() if r["found_solution"]}
        comparison = {}
        if not found:
            return comparison
        comparison["fastest"] = min(found, key=lambda a: found[a]["avg_search_time"])
        comparison["fewest_explored"] = min(found, key=lambda a: found[a]["explored_nodes"])
        comparison["shortest_path"] = min(found, key=lambda a: found[a]["path_length"])
        comparison["shortest_path_length"] = found[comparison["shortest_path"]]["path_length"]
        return comparison

    @staticmethod
    def _build_recommendations(results):
        recs = []
        found = {a: r for a, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between start and end; verify that the maze "
                "is connected and that the endpoints are passable."
            ]
        if len(found) < len(results):
            failed = [a for a in results if a not in found]
            recs.append(f"Algorithms that failed to find a path: {', '.join(failed)}.")

        shortest = min(r["path_length"] for r in found.values())
        optimal = sorted(a for a, r in found.items() if r["path_length"] == shortest)
        recs.append(f"Shortest path length is {shortest} cells; optimal algorithm(s): {', '.join(optimal)}.")

        fastest = min(found, key=lambda a: found[a]["avg_search_time"])
        recs.append(
            f"Fastest on this maze: {fastest} "
            f"({found[fastest]['avg_search_time'] * 1000:.3f} ms on average)."
        )
        fewest = min(found, key=lambda a: found[a]["explored_nodes"])
        recs.append(f"Fewest nodes explored: {fewest} ({found[fewest]['explored_nodes']} nodes).")

        for algo in found:
            if algo not in optimal:
                extra = found[algo]["path_length"] - shortest
                recs.append(
                    f"{algo} returned a path {extra} cell(s) longer than optimal; "
                    "avoid it when path quality matters."
                )

        if "astar" in found and "bfs" in found:
            bfs_nodes = found["bfs"]["explored_nodes"]
            astar_nodes = found["astar"]["explored_nodes"]
            if bfs_nodes > 0 and astar_nodes <= 0.5 * bfs_nodes:
                ratio = astar_nodes / bfs_nodes
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored; prefer A* for "
                    "large or complex mazes."
                )
            elif bfs_nodes > 0:
                recs.append(
                    "A* and BFS explored a similar number of nodes on this maze; "
                    "either is suitable."
                )

        if "astar" in optimal:
            recs.append("Overall recommendation: A* for optimal paths with low search cost.")
        elif "bfs" in optimal:
            recs.append("Overall recommendation: BFS for guaranteed shortest paths on small or multi-path mazes.")
        else:
            recs.append("Overall recommendation: DFS only when any valid path is acceptable.")
        return recs

    @staticmethod
    def _format_report(results, recommendations):
        lines = [
            f"{'Algorithm':<10}{'Found':<8}{'Avg time (ms)':<16}{'Std (ms)':<12}"
            f"{'Explored':<12}{'Path length':<12}",
        ]
        for algo, r in results.items():
            lines.append(
                f"{algo:<10}{str(r['found_solution']):<8}"
                f"{r['avg_search_time'] * 1000:<16.4f}{r['std_search_time'] * 1000:<12.4f}"
                f"{r['explored_nodes']:<12}{r['path_length']:<12}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _difficulty(score):
        for upper, label in DIFFICULTY_LEVELS:
            if score < upper:
                return label
        return DIFFICULTY_LEVELS[-1][1]
