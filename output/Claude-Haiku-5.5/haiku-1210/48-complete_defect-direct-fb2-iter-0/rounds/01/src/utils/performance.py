"""Performance analysis: algorithm comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional

import config
from path_finder import PathFinder, normalize_algorithm_name
from utils.grid import OPEN, analyze_matrix, bfs_distances, open_neighbors


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self._finder = path_finder or PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Any = None,
        iterations: Any = None,
    ) -> Dict[str, Any]:
        """Run the given algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: Maze matrix (0 open, 1 wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.
            algorithms: List of algorithm names (default dfs, bfs, astar).
            iterations: Number of test iterations per algorithm (default 5).

        Returns:
            Dictionary with success, error, per-algorithm statistics, the
            time / explored / path length comparisons, the best algorithm per
            criterion, a textual report and a list of "recommendations" (str).
        """
        response: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithms": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_algorithm": None,
            "report": "",
            "recommendations": [],
        }
        try:
            from utils.grid import parse_point, check_point_in_maze

            maze = analyze_matrix(maze_matrix)
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            check_point_in_maze(maze, start, "start_point")
            check_point_in_maze(maze, end, "end_point")

            if algorithms is None:
                algorithms = list(config.DEFAULT_ALGORITHMS)
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not algorithms:
                raise ValueError("algorithms list must not be empty")
            names: List[str] = []
            for algo in algorithms:
                name = normalize_algorithm_name(algo)
                if name is None:
                    raise ValueError(f"unsupported algorithm {algo!r}; choose from dfs, bfs, astar")
                if name not in names:
                    names.append(name)

            if iterations is None:
                iterations = config.DEFAULT_ITERATIONS
            if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}")

            for name in names:
                times: List[float] = []
                explored: List[int] = []
                last: Dict[str, Any] = {}
                for _ in range(iterations):
                    res = self._finder.solve(name, maze, start, end)
                    if res.get("error"):
                        raise ValueError(res["error"])
                    times.append(res["search_time"])
                    explored.append(res["explored_nodes_count"])
                    last = res
                response["algorithms"][name] = {
                    "found_solution": bool(last["found_solution"]),
                    "path_length": int(last["path_length"]),
                    "avg_search_time": statistics.mean(times),
                    "min_search_time": min(times),
                    "max_search_time": max(times),
                    "std_search_time": statistics.pstdev(times),
                    "avg_explored_nodes": statistics.mean(explored),
                    "iterations": iterations,
                }

            for name in names:
                stats = response["algorithms"][name]
                response["time_comparison"][name] = stats["avg_search_time"]
                response["explored_comparison"][name] = stats["avg_explored_nodes"]
                response["path_length_comparison"][name] = stats["path_length"]

            found = [n for n in names if response["algorithms"][n]["found_solution"]]
            if found:
                response["fastest_algorithm"] = min(
                    found, key=lambda n: response["algorithms"][n]["avg_search_time"]
                )
                response["fewest_explored_algorithm"] = min(
                    found, key=lambda n: response["algorithms"][n]["avg_explored_nodes"]
                )
                response["shortest_path_algorithm"] = min(
                    found, key=lambda n: response["algorithms"][n]["path_length"]
                )

            response["report"] = self._build_report(maze.shape, start, end, iterations, names, response)
            response["recommendations"] = self._build_recommendations(names, response)
            response["success"] = True
        except (TypeError, ValueError) as exc:
            response["error"] = str(exc)
            response["recommendations"] = [
                "Comparison could not be completed; fix the reported input error and retry."
            ]
        return response

    @staticmethod
    def _build_report(shape, start, end, iterations, names, response) -> str:
        lines = [
            "Algorithm performance comparison report",
            f"Maze shape: {shape[0]}x{shape[1]}",
            f"Start: {list(start)}  End: {list(end)}  Iterations: {iterations}",
            "",
            f"{'Algorithm':<10}{'Avg time (s)':>16}{'Avg explored':>16}{'Path length':>14}{'Found':>8}",
        ]
        for name in names:
            s = response["algorithms"][name]
            lines.append(
                f"{name:<10}{s['avg_search_time']:>16.6f}{s['avg_explored_nodes']:>16.1f}"
                f"{s['path_length']:>14d}{str(s['found_solution']):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _build_recommendations(names, response) -> List[str]:
        recs: List[str] = []
        algos = response["algorithms"]
        found = [n for n in names if algos[n]["found_solution"]]
        if not found:
            recs.append(
                "No algorithm found a path between start and end; verify the maze connectivity."
            )
            return recs

        shortest = response["shortest_path_algorithm"]
        shortest_len = algos[shortest]["path_length"]
        recs.append(
            f"For the shortest path use '{shortest}' (path length {shortest_len} cells)."
        )
        if "bfs" in found and "astar" in found:
            bfs_exp = algos["bfs"]["avg_explored_nodes"]
            astar_exp = algos["astar"]["avg_explored_nodes"]
            if bfs_exp > 0:
                pct = astar_exp / bfs_exp * 100.0
                recs.append(
                    f"'astar' explored {pct:.1f}% of the nodes explored by 'bfs' while "
                    "guaranteeing an optimal path; prefer 'astar' for large or complex mazes."
                )
        if "dfs" in found and algos["dfs"]["path_length"] > shortest_len:
            recs.append(
                f"'dfs' returned a longer path ({algos['dfs']['path_length']} cells); use it "
                "only when any path is acceptable and memory is limited."
            )
        fastest = response["fastest_algorithm"]
        recs.append(
            f"'{fastest}' had the lowest average search time "
            f"({algos[fastest]['avg_search_time']:.6f}s); recommended for speed-critical use."
        )
        return recs

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate maze complexity from path length, branch points and dead ends.

        The path is measured from the first open cell (row-major) to the open
        cell farthest from it. Branch points have 3+ open neighbours; dead ends
        have exactly one. The complexity score ranges 0-100.

        Returns:
            Dictionary with success, error, complexity_score, path_length (cells),
            branch_points, dead_ends, open_cells and difficulty.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty": None,
        }
        try:
            maze = analyze_matrix(maze_matrix)
            grid = maze.tolist()
            open_cells = [
                (r, c)
                for r, row in enumerate(grid)
                for c, value in enumerate(row)
                if value == OPEN
            ]
            if not open_cells:
                raise ValueError("maze has no open cells")
            start = open_cells[0]
            dist = bfs_distances(grid, start)
            far = max(dist, key=lambda k: (dist[k], -k[0], -k[1]))
            path_length = dist[far] + 1

            branch = 0
            dead = 0
            for cell in open_cells:
                degree = len(open_neighbors(grid, cell))
                if degree >= 3:
                    branch += 1
                elif degree == 1:
                    dead += 1

            n = len(open_cells)
            path_ratio = path_length / n
            branch_ratio = branch / n
            dead_ratio = dead / n
            score = 100.0 * (
                0.4 * min(1.0, path_ratio * 2)
                + 0.3 * min(1.0, branch_ratio * 5)
                + 0.3 * min(1.0, dead_ratio * 5)
            )
            score = round(max(0.0, min(100.0, score)), 2)

            difficulty = config.DIFFICULTY_EXPERT_LABEL
            for threshold, label in config.DIFFICULTY_THRESHOLDS:
                if score < threshold:
                    difficulty = label
                    break

            result.update(
                success=True,
                complexity_score=score,
                path_length=path_length,
                branch_points=branch,
                dead_ends=dead,
                open_cells=n,
                difficulty=difficulty,
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
