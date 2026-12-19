"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

import config
from maze_validator import check_endpoints, coerce_maze, is_connected, normalize_algorithm
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and scores maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Benchmark several pathfinding algorithms on one maze.

        Args:
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with keys:
                success (bool), error (str or None),
                algorithms (per-algorithm statistics),
                comparison (fastest, fewest_explored, shortest_path, explored/path/time tables),
                recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "algorithms": {},
            "comparison": {},
            "recommendations": [],
        }
        try:
            maze = coerce_maze(maze_matrix)
            start, end = check_endpoints(maze, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            report["recommendations"].append("Fix the input errors and rerun the comparison.")
            return report

        for name in names:
            report["algorithms"][name] = self._benchmark(name, maze, start, end, runs)
        report["comparison"] = self._compare(report["algorithms"])
        report["recommendations"] = self._recommend(report["algorithms"], report["comparison"])
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix):
        """Compute a complexity score and structural statistics for a maze.

        Returns:
            dict with keys:
                success (bool), error (str or None), complexity_score (float 0-100),
                difficulty_level (str), path_length (int), branch_points (int),
                dead_ends (int), statistics (dict with detailed values).
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "statistics": {},
        }
        try:
            maze = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        grid = maze == 0
        open_cells = int(np.count_nonzero(grid))
        if open_cells == 0:
            report["error"] = "maze has no open cells (path)"
            return report

        rows, cols = maze.shape
        total_cells = rows * cols
        padded = np.pad(grid.astype(np.int32), 1, mode="constant")
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:]) * grid
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))

        open_coords = np.argwhere(grid)
        start = [0, 0] if grid[0, 0] else [int(open_coords[0][0]), int(open_coords[0][1])]
        end = [int(open_coords[-1][0]), int(open_coords[-1][1])]
        search = self._finder.solve("bfs", maze, start, end)
        path_length = int(search["path_length"]) if search["found_solution"] else 0
        connected = is_connected(maze)

        size_term = min(1.0, open_cells / config.COMPLEXITY_SIZE_REFERENCE)
        path_term = min(1.0, path_length / max(1, rows + cols))
        branch_term = min(1.0, branch_points / max(1, open_cells) * config.BRANCH_RATIO_SCALE)
        weights = config.COMPLEXITY_WEIGHTS
        score = (weights["size"] * size_term
                 + weights["path"] * path_term
                 + weights["branch"] * branch_term)
        score = round(float(score), 2)

        level = config.DIFFICULTY_TOP_LEVEL
        for name, threshold in config.DIFFICULTY_LEVELS:
            if score < threshold:
                level = name
                break

        statistics = {
            "rows": int(rows),
            "cols": int(cols),
            "total_cells": int(total_cells),
            "open_cells": open_cells,
            "wall_cells": int(total_cells - open_cells),
            "wall_ratio": round((total_cells - open_cells) / total_cells, 4),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "connected": connected,
            "start_point": start,
            "end_point": end,
            "size_term": round(size_term, 4),
            "path_term": round(path_term, 4),
            "branch_term": round(branch_term, 4),
        }
        report.update({
            "success": True,
            "complexity_score": score,
            "difficulty_level": level,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": statistics,
        })
        return report

    # ----- helpers -----

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        if len(algorithms) == 0:
            raise ValueError("algorithms list must not be empty")
        names = []
        for algorithm in algorithms:
            name = normalize_algorithm(algorithm, config.SOLVING_ALGORITHMS)
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1 or iterations > config.MAX_ITERATIONS:
            raise ValueError(f"iterations must be between 1 and {config.MAX_ITERATIONS}")
        return int(iterations)

    def _benchmark(self, name, maze, start, end, runs):
        times, explored, lengths = [], [], []
        found_all = True
        for _ in range(runs):
            res = self._finder.solve(name, maze, start, end)
            if not res["success"]:
                return {"found_solution": False, "error": res["error"], "runs": runs}
            times.append(res["search_time"])
            explored.append(res["explored_nodes_count"])
            lengths.append(res["path_length"])
            found_all = found_all and res["found_solution"]
        return {
            "found_solution": found_all,
            "error": None,
            "runs": runs,
            "mean_time": float(np.mean(times)),
            "min_time": float(np.min(times)),
            "max_time": float(np.max(times)),
            "std_time": float(np.std(times)),
            "mean_explored": float(np.mean(explored)),
            "path_length": int(lengths[0]),
        }

    @staticmethod
    def _compare(algos):
        found = {n: d for n, d in algos.items() if d.get("found_solution")}
        comparison = {
            "mean_times": {n: d["mean_time"] for n, d in algos.items() if "mean_time" in d},
            "mean_explored": {n: d["mean_explored"] for n, d in algos.items() if "mean_explored" in d},
            "path_lengths": {n: d["path_length"] for n, d in algos.items() if "path_length" in d},
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": None,
            "astar_vs_bfs_explored_ratio": None,
        }
        if found:
            comparison["fastest"] = min(found, key=lambda n: found[n]["mean_time"])
            comparison["fewest_explored"] = min(found, key=lambda n: found[n]["mean_explored"])
            comparison["shortest_path"] = min(found, key=lambda n: found[n]["path_length"])
        if "astar" in found and "bfs" in found and found["bfs"]["mean_explored"] > 0:
            comparison["astar_vs_bfs_explored_ratio"] = round(
                found["astar"]["mean_explored"] / found["bfs"]["mean_explored"], 4)
        return comparison

    @staticmethod
    def _recommend(algos, comparison):
        recs = []
        found = {n: d for n, d in algos.items() if d.get("found_solution")}
        if not found:
            return ["No algorithm found a path; the maze may be disconnected or the endpoints unreachable."]

        recs.append(f"Fastest algorithm on this maze: {comparison['fastest']}.")
        recs.append(f"Fewest explored nodes: {comparison['fewest_explored']}.")
        shortest_len = min(d["path_length"] for d in found.values())
        recs.append(f"Shortest path length found: {shortest_len} nodes.")

        if "dfs" in found and found["dfs"]["path_length"] > shortest_len:
            recs.append("DFS path is longer than the shortest path; use BFS or A* when path length matters.")

        optimal = [n for n in ("bfs", "astar") if n in found]
        if optimal:
            best = min(optimal, key=lambda n: found[n]["mean_time"])
            recs.append(f"Recommended algorithm: {best} (optimal path, lowest mean search time among optimal solvers).")
            if "astar" in optimal:
                recs.append("A* is recommended for large or complex mazes: it returns an optimal path "
                            "while exploring fewer nodes than BFS.")
            if "bfs" in optimal and "astar" in optimal and comparison.get("astar_vs_bfs_explored_ratio") is not None:
                recs.append(f"A* explored {comparison['astar_vs_bfs_explored_ratio'] * 100:.1f}% of the nodes BFS explored.")
        else:
            recs.append("Recommended algorithm: dfs (no optimal solver was included; path may not be shortest).")
        return recs
