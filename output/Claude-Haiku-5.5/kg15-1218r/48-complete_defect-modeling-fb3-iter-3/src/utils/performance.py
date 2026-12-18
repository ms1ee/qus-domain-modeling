"""Algorithm performance comparison and maze complexity evaluation."""
import statistics

import numpy as np

from algorithms.common import open_neighbors, to_maze_array, to_point
from path_finder import SOLVERS, PathFinder

VALID_ALGORITHMS = tuple(SOLVERS.keys())


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and scores maze complexity."""

    def __init__(self, path_finder=None):
        """Create an analyzer.

        Args:
            path_finder: Optional PathFinder instance to use for solving.
        """
        self._finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: Maze matrix (0 open, 1 wall).
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: List of algorithm names ("dfs", "bfs", "astar").
            iterations: Number of runs per algorithm (positive int).

        Returns:
            Dict with success, error, time_statistics, nodes_explored_comparison,
            path_length_comparison, found_solution, recommendations (list[str])
            and iterations.
        """
        try:
            arr = to_maze_array(maze_matrix)
            start = to_point(start_point, arr.shape, "start_point")
            end = to_point(end_point, arr.shape, "end_point")
            if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)):
                raise ValueError("iterations must be an integer")
            if iterations < 1:
                raise ValueError("iterations must be at least 1")
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not algorithms:
                raise ValueError("at least one algorithm must be given")
            names = []
            for alg in algorithms:
                name = alg.strip().lower() if isinstance(alg, str) else alg
                if name not in VALID_ALGORITHMS:
                    raise ValueError(
                        f"unknown algorithm '{alg}'; choose from {list(VALID_ALGORITHMS)}"
                    )
                if name not in names:
                    names.append(name)
        except ValueError as exc:
            return self._error(str(exc))

        time_stats, nodes, lengths, found = {}, {}, {}, {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self._finder.solve(name, arr, start, end)
                if not res["success"]:
                    return self._error(res["error"])
                times.append(res["search_time"])
                last = res
            time_stats[name] = {
                "mean": statistics.fmean(times),
                "min": min(times),
                "max": max(times),
                "runs": int(iterations),
            }
            nodes[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]

        recommendations = self._recommend(names, time_stats, nodes, lengths, found)
        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "time_statistics": time_stats,
            "nodes_explored_comparison": nodes,
            "path_length_comparison": lengths,
            "found_solution": found,
            "recommendations": recommendations,
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommendations": [],
        }

    @staticmethod
    def _recommend(names, time_stats, nodes, lengths, found):
        solved = [n for n in names if found[n]]
        if not solved:
            return ["No algorithm found a path: check that the maze is connected "
                    "and that the endpoints are open cells."]
        recs = []
        fastest = min(solved, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest average search time: {fastest} "
            f"({time_stats[fastest]['mean']:.6f} s)."
        )
        shortest = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == shortest]
        recs.append(
            f"Shortest path length: {shortest} steps; "
            f"optimal algorithm(s): {', '.join(optimal)}."
        )
        fewest = min(solved, key=lambda n: nodes[n])
        recs.append(f"Fewest nodes explored: {fewest} ({nodes[fewest]} nodes).")
        if "astar" in optimal:
            recs.append("Recommendation: use A* for optimal paths with efficient search, "
                        "especially on large or complex mazes.")
        elif "bfs" in optimal:
            recs.append("Recommendation: use BFS when the shortest path is required on "
                        "multi-path mazes.")
        if "dfs" in solved and "dfs" not in optimal:
            recs.append("DFS found a non-optimal path: use it only when any valid path "
                        "is acceptable and memory is limited.")
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        If endpoints are omitted, the first and last open cells in row-major
        order are used. The path length is the BFS shortest path between them.

        Complexity score (0-100) = 100 * (0.5 * path_term + 0.25 * branch_term
        + 0.25 * dead_end_term), where each term is capped at 1 and
        normalized by the number of open cells.

        Returns:
            Dict with success, error, complexity_score, path_length,
            branch_point_count, dead_end_count, difficulty_level, path_found,
            start_point, end_point and open_cell_count.
        """
        try:
            arr = to_maze_array(maze_matrix)
            open_cells = np.argwhere(arr == 0)
            open_count = int(open_cells.shape[0])
            if open_count == 0:
                raise ValueError("maze contains no open cells")
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = to_point(start_point, arr.shape, "start_point")
            if end_point is None:
                end = (int(open_cells[-1][0]), int(open_cells[-1][1]))
            else:
                end = to_point(end_point, arr.shape, "end_point")
            if arr[start] == 1 or arr[end] == 1:
                raise ValueError("start_point and end_point must be open cells")
        except ValueError as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "path_length": None, "branch_point_count": None,
                    "dead_end_count": None, "difficulty_level": None,
                    "path_found": None, "start_point": None, "end_point": None,
                    "open_cell_count": None}

        res = self._finder.solve("bfs", arr, start, end)
        if not res["success"]:
            return {"success": False, "error": res["error"], "complexity_score": None,
                    "path_length": None, "branch_point_count": None,
                    "dead_end_count": None, "difficulty_level": None,
                    "path_found": None, "start_point": None, "end_point": None,
                    "open_cell_count": None}
        path_length = int(res["path_length"])

        branch = 0
        dead = 0
        for r, c in open_cells.tolist():
            degree = sum(1 for _ in open_neighbors(arr, (r, c)))
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        path_term = min(1.0, path_length / max(1.0, open_count * 0.25))
        branch_term = min(1.0, (branch / open_count) / 0.25)
        dead_term = min(1.0, (dead / open_count) / 0.2)
        score = round(100.0 * (0.5 * path_term + 0.25 * branch_term + 0.25 * dead_term), 2)

        if score < 25:
            level = "Easy"
        elif score < 50:
            level = "Medium"
        elif score < 75:
            level = "Hard"
        else:
            level = "Expert"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_point_count": int(branch),
            "dead_end_count": int(dead),
            "difficulty_level": level,
            "path_found": bool(res["found_solution"]),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "open_cell_count": open_count,
        }
