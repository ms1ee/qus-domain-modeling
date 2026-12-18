"""Performance comparison and complexity evaluation of maze algorithms."""

import numbers
import time  # noqa: F401 - kept for timing extensions

import numpy as np

from algorithms.bfs_solver import solve_bfs
from algorithms.common import flood_fill, neighbors, normalize_algorithm_name
from config import DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, DIFFICULTY_TOP_LABEL, PATH, SUPPORTED_SOLVERS
from maze_validator import MazeValidator
from path_finder import PathFinder

_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._path_finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run the selected solvers repeatedly and build a comparison report.

        Args:
            maze_matrix: maze matrix (0 path, 1 wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with success, error, results (per algorithm timing, explored
            nodes, path length), fastest, most_efficient, shortest_path_algorithms,
            recommended and recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "fastest": None,
            "most_efficient": None,
            "shortest_path_algorithms": [],
            "recommended": None,
            "recommendations": [],
        }
        try:
            if algorithms is None:
                algorithms = list(SUPPORTED_SOLVERS)
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names = []
            for item in algorithms:
                name = normalize_algorithm_name(item)
                if name not in SUPPORTED_SOLVERS:
                    raise ValueError(f"unsupported algorithm {item!r}")
                if name not in names:
                    names.append(name)

            if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, numbers.Integral) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            if start_point is None or end_point is None:
                raise ValueError("start_point and end_point are required for comparison")

            check = self._validator.validate(maze_matrix, start_point, end_point)
            if not check["valid"]:
                raise ValueError(f"invalid maze: {check['error_message']}")

            for name in names:
                times = []
                last = None
                for _ in range(int(iterations)):
                    last = self._path_finder.solve(name, maze_matrix, start_point, end_point)
                    if last["error"]:
                        raise ValueError(f"{_LABELS[name]} failed: {last['error']}")
                    times.append(last["search_time"])
                report["results"][name] = {
                    "average_time": float(np.mean(times)),
                    "min_time": float(np.min(times)),
                    "max_time": float(np.max(times)),
                    "found_solution": last["found_solution"],
                    "explored_nodes_count": last["explored_nodes_count"],
                    "path_length": last["path_length"],
                    "iterations": int(iterations),
                }
            report["success"] = True
            self._build_recommendations(report)
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - analyzer must never crash
            report["error"] = f"comparison failed: {exc}"
        return report

    def _build_recommendations(self, report):
        results = report["results"]
        found = {n: r for n, r in results.items() if r["found_solution"]}
        recs = report["recommendations"]
        if not found:
            recs.append("No algorithm found a path: the start and end points are not connected in this maze.")
            return

        fastest = min(found, key=lambda n: found[n]["average_time"])
        most_efficient = min(found, key=lambda n: found[n]["explored_nodes_count"])
        shortest_length = min(found[n]["path_length"] for n in found)
        shortest = [n for n in found if found[n]["path_length"] == shortest_length]
        report["fastest"] = fastest
        report["most_efficient"] = most_efficient
        report["shortest_path_algorithms"] = shortest

        recs.append(
            f"Fastest runtime: {_LABELS[fastest]} (average {found[fastest]['average_time']:.6f} s)."
        )
        recs.append(
            f"Fewest explored nodes: {_LABELS[most_efficient]} ({found[most_efficient]['explored_nodes_count']} nodes)."
        )
        recs.append(
            f"Optimal path length {shortest_length}: {', '.join(_LABELS[n] for n in shortest)}."
        )
        for name in found:
            if found[name]["path_length"] > shortest_length:
                recs.append(
                    f"{_LABELS[name]} returned a path of length {found[name]['path_length']} "
                    f"(optimal is {shortest_length}); avoid it when path quality matters."
                )
        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")

        recommended = min(shortest, key=lambda n: found[n]["explored_nodes_count"])
        report["recommended"] = recommended
        if recommended == "astar":
            recs.append("Recommendation: use A* for this maze (optimal path with the fewest expansions among optimal solvers).")
        else:
            recs.append(f"Recommendation: use {_LABELS[recommended]} for this maze (optimal path with the fewest expansions).")

    def evaluate_complexity(self, maze_matrix):
        """Evaluate structural complexity of a maze.

        The score is path_length + 0.5 * (branch points + dead ends), so larger
        and more intricate mazes receive higher scores.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (path_length, branch_points, dead_ends, open_cells, wall_cells, shape,
            solution_found).
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        try:
            grid, errors = self._validator.check_format(maze_matrix)
            if errors:
                raise ValueError(errors[0])
            open_positions = np.argwhere(grid == PATH)
            if open_positions.size == 0:
                raise ValueError("maze contains no open cells (path cells)")

            cells = grid.tolist()
            start = (int(open_positions[0][0]), int(open_positions[0][1]))
            end = (int(open_positions[-1][0]), int(open_positions[-1][1]))
            solved = solve_bfs(grid, list(start), list(end))
            path_length = solved["path_length"] if solved["found_solution"] else 0

            branch_points = 0
            dead_ends = 0
            for r, c in open_positions:
                degree = len(neighbors(cells, int(r), int(c)))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = float(path_length) + 0.5 * (branch_points + dead_ends)
            difficulty = DIFFICULTY_TOP_LABEL
            for upper, label in DIFFICULTY_THRESHOLDS:
                if score <= upper:
                    difficulty = label
                    break

            report.update(
                success=True,
                complexity_score=round(score, 2),
                difficulty=difficulty,
                statistics={
                    "path_length": int(path_length),
                    "branch_points": int(branch_points),
                    "dead_ends": int(dead_ends),
                    "open_cells": int(open_positions.shape[0]),
                    "wall_cells": int(np.sum(grid == 1)),
                    "shape": [int(grid.shape[0]), int(grid.shape[1])],
                    "solution_found": bool(solved["found_solution"]),
                },
            )
        except ValueError as exc:
            report["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - analyzer must never crash
            report["error"] = f"complexity evaluation failed: {exc}"
        return report
