"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from config import DEFAULT_ITERATIONS, PATH, SUPPORTED_SOLVERS
from maze_validator import MazeValidator, to_binary_matrix
from path_finder import PathFinder, normalize_algorithm


def _mean(values):
    return float(np.mean(values)) if values else 0.0


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=DEFAULT_ITERATIONS,
    ):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2-D array of 0/1 values.
            start_point, end_point: [row, col] coordinates.
            algorithms: list of "dfs", "bfs", "astar" (aliases such as "A*"
                are accepted); default all three.
            iterations: positive number of repeated runs per algorithm.

        Returns:
            dict with keys success, error, iterations, results (per-algorithm
            statistics keyed by canonical name), comparison (fastest,
            fewest_explored, shortest_path), report (text table) and
            recommendations (list of str).
        """
        report = {
            "success": False,
            "error": None,
            "iterations": iterations,
            "results": {},
            "comparison": {},
            "report": "",
            "recommendations": [],
        }
        try:
            if algorithms is None:
                algorithms = list(SUPPORTED_SOLVERS)
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
                raise TypeError("algorithms must be a list of algorithm names")
            names = []
            for alg in algorithms:
                canonical = normalize_algorithm(alg)
                if canonical is None:
                    raise ValueError(f"unsupported algorithm {alg!r}")
                if canonical not in names:
                    names.append(canonical)
            if not names:
                raise ValueError("at least one algorithm is required")
            if (
                isinstance(iterations, bool)
                or not isinstance(iterations, (int, np.integer))
                or iterations < 1
            ):
                raise ValueError("iterations must be a positive integer")
            iterations = int(iterations)
            report["iterations"] = iterations

            check = self._validator.validate_for_search(maze_matrix, start_point, end_point)
            if not check["valid"]:
                raise ValueError(check["message"])
            matrix = to_binary_matrix(maze_matrix)

            for name in names:
                times, explored, lengths = [], [], []
                found_all = True
                error = None
                for _ in range(iterations):
                    res = self._finder.solve(name, matrix, start_point, end_point)
                    times.append(res["search_time"])
                    explored.append(res["explored_nodes_count"])
                    if res["found_solution"]:
                        lengths.append(res["path_length"])
                    else:
                        found_all = False
                        error = res["error"]
                report["results"][name] = {
                    "found_solution": found_all,
                    "iterations": iterations,
                    "avg_search_time": _mean(times),
                    "min_search_time": float(min(times)),
                    "max_search_time": float(max(times)),
                    "avg_explored_nodes": _mean(explored),
                    "avg_path_length": _mean(lengths) if lengths else None,
                    "error": error,
                }

            report["comparison"] = self._comparison(report["results"], names)
            report["report"] = self._format_report(report["results"], names, iterations)
            report["recommendations"] = self._recommend(report["results"], names)
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report

    @staticmethod
    def _comparison(results, names):
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            return {"fastest": None, "fewest_explored": None, "shortest_path": None}
        return {
            "fastest": min(found, key=lambda n: results[n]["avg_search_time"]),
            "fewest_explored": min(found, key=lambda n: results[n]["avg_explored_nodes"]),
            "shortest_path": min(found, key=lambda n: results[n]["avg_path_length"]),
        }

    @staticmethod
    def _format_report(results, names, iterations):
        header = (
            f"{'Algorithm':<10}{'Avg time (s)':>15}{'Explored':>12}"
            f"{'Path length':>14}{'Found':>8}"
        )
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iterations}",
            "",
            header,
            "-" * len(header),
        ]
        for name in names:
            stats = results[name]
            length = (
                f"{stats['avg_path_length']:.1f}"
                if stats["avg_path_length"] is not None
                else "-"
            )
            lines.append(
                f"{name:<10}{stats['avg_search_time']:>15.6f}"
                f"{stats['avg_explored_nodes']:>12.1f}{length:>14}"
                f"{str(stats['found_solution']):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend(results, names):
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            return [
                "No algorithm found a path; check that the start and end points "
                "are connected in the maze."
            ]
        recs = []
        shortest = min(results[n]["avg_path_length"] for n in found)
        optimal = [n for n in found if results[n]["avg_path_length"] == shortest]
        recs.append(
            f"Shortest path length {shortest:.0f} was found by: {', '.join(optimal)}."
        )
        fastest = min(found, key=lambda n: results[n]["avg_search_time"])
        recs.append(f"Fastest algorithm on this maze: {fastest}.")
        fewest = min(found, key=lambda n: results[n]["avg_explored_nodes"])
        recs.append(f"Fewest explored nodes: {fewest}.")

        if "dfs" in found and "dfs" not in optimal:
            recs.append(
                "DFS path is not optimal; use BFS or A* when the shortest path is "
                "required. DFS suits single-path scenarios with low memory use."
            )
        if "astar" in optimal and "bfs" in optimal:
            bfs_nodes = results["bfs"]["avg_explored_nodes"]
            astar_nodes = results["astar"]["avg_explored_nodes"]
            if bfs_nodes > 0 and astar_nodes < bfs_nodes:
                ratio = 100.0 * astar_nodes / bfs_nodes
                recs.append(
                    f"A* is recommended for complex mazes: optimal path while exploring "
                    f"{ratio:.1f}% of the nodes BFS explored."
                )
            else:
                recs.append(
                    "BFS is suitable for multi-path mazes; A* offers no advantage here."
                )
        elif "astar" in optimal:
            recs.append(
                "A* is recommended for complex mazes: it guarantees an optimal path "
                "with heuristic guidance."
            )
        elif "bfs" in optimal:
            recs.append(
                "BFS is recommended for multi-path mazes where the shortest path is required."
            )
        return recs

    @staticmethod
    def _default_endpoints(matrix):
        open_cells = np.argwhere(matrix == PATH)
        sums = open_cells[:, 0] + open_cells[:, 1]
        start = open_cells[int(np.argmin(sums))]
        end = open_cells[int(np.argmax(sums))]
        return [int(start[0]), int(start[1])], [int(end[0]), int(end[1])]

    @staticmethod
    def _junction_counts(matrix):
        open_mask = matrix == PATH
        padded = np.pad(open_mask, 1, mode="constant", constant_values=False).astype(np.int32)
        neighbors = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch = open_mask & (neighbors >= 3)
        dead = open_mask & (neighbors == 1)
        return int(np.count_nonzero(branch)), int(np.count_nonzero(dead))

    @staticmethod
    def _difficulty(score):
        if score < 25:
            return "easy"
        if score < 50:
            return "medium"
        if score < 75:
            return "hard"
        return "expert"

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        Start is the open cell with the smallest row+col and end the one with the
        largest. Score (0-100) combines the shortest path share of open cells
        (weight 0.5), branch point density (0.25) and dead end density (0.25),
        each capped at 1.

        Returns:
            dict with success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, open_cells, wall_cells, start_point,
            end_point and path_found.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "wall_cells": 0,
            "start_point": None,
            "end_point": None,
            "path_found": False,
        }
        try:
            matrix = to_binary_matrix(maze_matrix)
            open_cells = int(np.count_nonzero(matrix == PATH))
            if open_cells == 0:
                raise ValueError("maze has no open cells")
            start, end = self._default_endpoints(matrix)
            solved = self._finder.solve("bfs", matrix, start, end)
            path_length = solved["path_length"] if solved["found_solution"] else 0
            branch, dead = self._junction_counts(matrix)

            path_factor = min(1.0, (path_length / open_cells) / 0.25)
            branch_factor = min(1.0, (branch / open_cells) / 0.30)
            dead_factor = min(1.0, (dead / open_cells) / 0.15)
            score = 100.0 * (0.5 * path_factor + 0.25 * branch_factor + 0.25 * dead_factor)

            result.update(
                success=True,
                complexity_score=round(score, 2),
                difficulty=self._difficulty(score),
                path_length=path_length,
                branch_points=branch,
                dead_ends=dead,
                open_cells=open_cells,
                wall_cells=int(matrix.size - open_cells),
                start_point=start,
                end_point=end,
                path_found=bool(solved["found_solution"]),
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
