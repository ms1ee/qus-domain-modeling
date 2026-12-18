"""Performance comparison and maze complexity evaluation."""

from datetime import datetime

import numpy as np

from algorithms.search_utils import prepare_search
from maze_validator import normalize_point
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on the same maze.

    Attributes:
        iterations: default number of timing iterations per algorithm.
    """

    def __init__(self, iterations=3):
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            raise ValueError("iterations must be a positive integer")
        self.iterations = iterations
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: numpy.ndarray maze (0 open, 1 wall).
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: number of runs per algorithm (default: self.iterations).

        Returns:
            dict with success, error, iterations, algorithms, results,
            comparison, recommendations (list[str]) and generated_at.
        """
        if algorithms is None:
            algorithms = list(PathFinder.SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._failure("algorithms must be a non-empty list of algorithm names.")

        names = []
        for algorithm in algorithms:
            key = algorithm.lower() if isinstance(algorithm, str) else None
            if key not in PathFinder.SUPPORTED_ALGORITHMS:
                return self._failure(
                    f"Unsupported algorithm {algorithm!r}; choose from "
                    f"{list(PathFinder.SUPPORTED_ALGORITHMS)}."
                )
            if key not in names:
                names.append(key)

        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
            return self._failure("iterations must be a positive integer.")

        _, _, _, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return self._failure(error)

        results = {}
        for name in names:
            times = []
            explored_counts = []
            last = None
            for _ in range(runs):
                last = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if last["error"]:
                    return self._failure(last["error"])
                times.append(last["search_time"])
                explored_counts.append(last["explored_nodes_count"])
            results[name] = {
                "found_solution": last["found_solution"],
                "path_length": last["path_length"],
                "explored_nodes": last["explored_nodes_count"],
                "avg_explored_nodes": float(np.mean(explored_counts)),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
            }

        comparison = self._build_comparison(results, names)
        recommendations = self._build_recommendations(results, names)
        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "algorithms": names,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }

    @staticmethod
    def _build_comparison(results, names):
        found = [name for name in names if results[name]["found_solution"]]
        comparison = {
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": None,
            "search_time_by_algorithm": {n: results[n]["avg_search_time"] for n in names},
            "explored_by_algorithm": {n: results[n]["explored_nodes"] for n in names},
            "path_length_by_algorithm": {n: results[n]["path_length"] for n in names},
        }
        if found:
            comparison["fastest"] = min(found, key=lambda n: results[n]["avg_search_time"])
            comparison["fewest_explored"] = min(found, key=lambda n: results[n]["explored_nodes"])
            comparison["shortest_path"] = min(found, key=lambda n: results[n]["path_length"])
        return comparison

    @staticmethod
    def _build_recommendations(results, names):
        recommendations = []
        found = [name for name in names if results[name]["found_solution"]]
        if not found:
            recommendations.append(
                "No algorithm found a path; the start and end points may be disconnected."
            )
            return recommendations

        missing = [name for name in names if name not in found]
        if missing:
            recommendations.append(
                f"No path found by {', '.join(missing)}; results for those algorithms are excluded."
            )

        if "bfs" in found and "astar" in found:
            bfs_len = results["bfs"]["path_length"]
            astar_len = results["astar"]["path_length"]
            if bfs_len == astar_len:
                bfs_nodes = results["bfs"]["explored_nodes"]
                astar_nodes = results["astar"]["explored_nodes"]
                ratio = astar_nodes / bfs_nodes if bfs_nodes else 1.0
                recommendations.append(
                    f"A* and BFS both found an optimal path of length {bfs_len}; "
                    f"A* explored {astar_nodes} nodes versus {bfs_nodes} for BFS "
                    f"({ratio:.0%})."
                )
                if ratio < 0.8:
                    recommendations.append(
                        "Use A* for large or complex mazes: it guarantees the optimal path "
                        "while exploring substantially fewer nodes."
                    )
                else:
                    recommendations.append(
                        "On this maze A* offers little advantage over BFS; BFS is simpler "
                        "and equally optimal."
                    )

        if "dfs" in found and "bfs" in found:
            dfs_len = results["dfs"]["path_length"]
            bfs_len = results["bfs"]["path_length"]
            if dfs_len > bfs_len:
                extra = (dfs_len - bfs_len) / bfs_len * 100.0
                recommendations.append(
                    f"DFS path is {extra:.1f}% longer than the shortest path; use BFS or A* "
                    "when optimality matters."
                )
            else:
                recommendations.append(
                    "DFS found a shortest-length path on this maze, but this is not guaranteed "
                    "in general."
                )
            recommendations.append(
                "DFS uses little memory and suits single-path or memory-constrained scenarios."
            )

        fastest = min(found, key=lambda n: results[n]["avg_search_time"])
        recommendations.append(
            f"{fastest} had the lowest average search time "
            f"({results[fastest]['avg_search_time']:.6f} s)."
        )
        return recommendations

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "algorithms": [],
            "results": {},
            "comparison": {},
            "recommendations": [],
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }


class ComplexityEvaluator:
    """Scores how complex a maze is to solve.

    Score (0-100) is a weighted mean of three capped ratios:
    path length, branch points (>= 3 open neighbors) and dead ends
    (exactly 1 open neighbor), each relative to the number of open cells.
    """

    DEFAULT_WEIGHTS = {"path_length": 0.4, "branch_points": 0.3, "dead_ends": 0.3}

    def __init__(self, scoring_weights=None):
        weights = dict(self.DEFAULT_WEIGHTS)
        if scoring_weights is not None:
            if not isinstance(scoring_weights, dict):
                raise TypeError("scoring_weights must be a dict")
            for key, value in scoring_weights.items():
                if key not in self.DEFAULT_WEIGHTS:
                    raise ValueError(f"Unknown weight key {key!r}")
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                    raise ValueError(f"Weight {key!r} must be a non-negative number")
                weights[key] = float(value)
            if sum(weights.values()) <= 0:
                raise ValueError("At least one scoring weight must be positive")
        self.scoring_weights = weights
        self.path_finder = PathFinder()

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze.

        Start defaults to the first open cell and end to the last open cell
        in row-major order.

        Returns:
            dict with success, error, complexity_score, path_length,
            branch_point_count, dead_end_count, open_cell_count, difficulty_level.
        """
        from maze_validator import MazeValidator

        errors = MazeValidator.check_format(maze_matrix)
        if errors:
            return self._failure(" ".join(errors))
        maze = np.asarray(maze_matrix)
        open_mask = maze == 0
        open_cells = np.argwhere(open_mask)
        if open_cells.size == 0:
            return self._failure("Maze contains no open cells.")

        if start_point is None:
            start = (int(open_cells[0][0]), int(open_cells[0][1]))
        else:
            start, error = normalize_point(start_point, maze.shape, "Start point")
            if error:
                return self._failure(error)
        if end_point is None:
            end = (int(open_cells[-1][0]), int(open_cells[-1][1]))
        else:
            end, error = normalize_point(end_point, maze.shape, "End point")
            if error:
                return self._failure(error)

        open_count = int(open_cells.shape[0])
        branch_count, dead_end_count = self._count_junctions(open_mask)
        solution = self.path_finder.solve("bfs", maze, list(start), list(end))
        if solution["error"]:
            return self._failure(solution["error"])
        if not solution["found_solution"]:
            return {
                "success": False,
                "error": "No path connects start and end; maze is not solvable.",
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": branch_count,
                "dead_end_count": dead_end_count,
                "open_cell_count": open_count,
                "difficulty_level": "Unsolvable",
            }

        path_length = solution["path_length"]
        path_ratio = min(1.0, path_length / open_count * 2.0)
        branch_ratio = min(1.0, branch_count / open_count * 4.0)
        dead_ratio = min(1.0, dead_end_count / open_count * 4.0)
        weights = self.scoring_weights
        weighted = (
            weights["path_length"] * path_ratio
            + weights["branch_points"] * branch_ratio
            + weights["dead_ends"] * dead_ratio
        ) / sum(weights.values())
        score = round(100.0 * weighted, 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_point_count": branch_count,
            "dead_end_count": dead_end_count,
            "open_cell_count": open_count,
            "difficulty_level": self._difficulty(score),
        }

    @staticmethod
    def _count_junctions(open_mask):
        padded = np.pad(open_mask, 1, constant_values=False).astype(int)
        neighbor_counts = (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        )
        is_open = open_mask.astype(bool)
        branch = int(np.count_nonzero(is_open & (neighbor_counts >= 3)))
        dead_ends = int(np.count_nonzero(is_open & (neighbor_counts == 1)))
        return branch, dead_ends

    @staticmethod
    def _difficulty(score):
        if score < 25:
            return "Easy"
        if score < 50:
            return "Medium"
        if score < 75:
            return "Hard"
        return "Very Hard"

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "difficulty_level": "Unknown",
        }
