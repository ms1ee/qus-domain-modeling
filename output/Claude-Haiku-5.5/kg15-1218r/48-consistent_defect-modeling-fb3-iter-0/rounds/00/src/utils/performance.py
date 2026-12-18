"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import (
    check_search_inputs,
    bfs_distances,
    normalize_algorithm_name,
    open_neighbors,
    validate_maze_matrix,
)
from path_finder import PathFinder


SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for the stack; usually O(depth) of the search tree",
    "bfs": "O(V) for the queue, visited set and parent links",
    "astar": "O(V) for open/closed sets and g-scores, plus the priority queue",
}

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V)",
}


class PerformanceAnalyzer:
    """Runs several pathfinders on one maze and builds a comparison report."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
    DEFAULT_ITERATIONS = 3

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.path_finder = PathFinder()

    @staticmethod
    def _error_report(message):
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_complexity": {},
            "time_complexity": {},
            "recommendations": [],
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = PerformanceAnalyzer.DEFAULT_ALGORITHMS
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        names = []
        for item in algorithms:
            name = normalize_algorithm_name(item)
            if name not in PathFinder.SUPPORTED_ALGORITHMS:
                raise ValueError(f"Unsupported algorithm '{item}' for comparison")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("At least one algorithm must be given")
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if iterations is None:
            return PerformanceAnalyzer.DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError(f"iterations must be an integer, got {type(iterations).__name__}")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Compare pathfinding algorithms on the same maze.

        Returns:
            dict with success, error, time_statistics, explored_node_comparison,
            path_length_comparison, found_solution, space_complexity,
            time_complexity and recommendations (list[str]).
        """
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return self._error_report(str(exc))

        time_stats = {}
        explored_means = {}
        path_lengths = {}
        found = {}
        space = {}
        time_complexity = {}
        for name in names:
            times = []
            explored = []
            last = None
            for _ in range(runs):
                result = self.path_finder.solve(name, maze, list(start), list(end))
                if result.get("error"):
                    return self._error_report(result["error"])
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                last = result
            time_stats[name] = {
                "mean_s": float(np.mean(times)),
                "min_s": float(np.min(times)),
                "max_s": float(np.max(times)),
                "std_s": float(np.std(times)),
                "iterations": runs,
            }
            explored_means[name] = float(np.mean(explored))
            path_lengths[name] = int(last["path_length"])
            found[name] = bool(last["found_solution"])
            space[name] = SPACE_COMPLEXITY[name]
            time_complexity[name] = TIME_COMPLEXITY[name]

        return {
            "success": True,
            "error": None,
            "time_statistics": time_stats,
            "explored_node_comparison": explored_means,
            "path_length_comparison": path_lengths,
            "found_solution": found,
            "space_complexity": space,
            "time_complexity": time_complexity,
            "recommendations": self._build_recommendations(names, time_stats, explored_means, path_lengths, found),
        }

    @staticmethod
    def _build_recommendations(names, time_stats, explored, lengths, found):
        recommendations = []
        found_names = [n for n in names if found[n]]
        if not found_names:
            recommendations.append("No algorithm found a path; verify that start and end are connected.")
            return recommendations

        fastest = min(found_names, key=lambda n: time_stats[n]["mean_s"])
        recommendations.append(
            f"Fastest on this maze: {fastest.upper()} (mean {time_stats[fastest]['mean_s']:.6f} s)."
        )
        fewest = min(found_names, key=lambda n: explored[n])
        recommendations.append(
            f"Fewest explored nodes: {fewest.upper()} ({explored[fewest]:.0f} nodes)."
        )

        shortest = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == shortest]
        if "bfs" in optimal or "astar" in optimal:
            names_text = ", ".join(n.upper() for n in optimal)
            recommendations.append(
                f"Shortest path length is {shortest}; {names_text} guarantee it. "
                "BFS is recommended when the shortest path must be guaranteed in multi-path mazes."
            )
        if "dfs" in found_names and lengths["dfs"] > shortest:
            recommendations.append(
                f"DFS path has {lengths['dfs']} cells versus the optimal {shortest}; DFS does not guarantee "
                "shortest paths but uses little memory, so it suits single-path mazes."
            )
        if "bfs" in found_names and "astar" in found_names and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio < 0.8:
                recommendations.append(
                    f"A* explored {ratio * 100:.0f}% of the nodes BFS explored while keeping optimality; "
                    "A* is recommended for larger or more complex mazes."
                )
            else:
                recommendations.append(
                    "A* gives little reduction in explored nodes on this maze; BFS is simple and equally optimal here. "
                    "A* is best kept for small, simple mazes or when heuristic guidance clearly helps."
                )
        return recommendations


class ComplexityEvaluator:
    """Scores maze complexity and reports branch points, dead ends and path details.

    Branch points and dead ends are reported separately and are not part of the
    path-based score (which uses path length and turns along the solution path).
    """

    def __init__(self):
        self.complexity_score = 0.0

    @staticmethod
    def _error_report(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "turns": 0,
            "difficulty_level": None,
            "start_point": None,
            "end_point": None,
        }

    @staticmethod
    def _difficulty(score):
        if score < 20:
            return "Easy"
        if score < 40:
            return "Medium"
        if score < 60:
            return "Hard"
        return "Very Hard"

    def evaluate(self, maze_matrix):
        """Evaluate a maze.

        Returns:
            dict with success, complexity_score, path_length, branch_points,
            dead_ends, turns, difficulty_level, start_point, end_point, error.
        """
        try:
            maze = validate_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error_report(str(exc))

        grid = maze.tolist()
        rows, cols = maze.shape
        open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == 0]
        if not open_cells:
            return self._error_report("Maze has no path cells")

        branch_points = 0
        dead_ends = 0
        for r, c in open_cells:
            degree = sum(1 for _ in open_neighbors(grid, r, c))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        start = min(open_cells, key=lambda p: (p[0] + p[1], p[0]))
        distances = bfs_distances(maze, start)
        end = max(
            open_cells,
            key=lambda p: (distances[p[0]][p[1]], -p[0], -p[1]) if distances[p[0]][p[1]] >= 0 else (-1, 0, 0),
        )
        solution = BFSSolver().solve(maze, list(start), list(end))
        path = solution["path"]
        path_length = len(path)

        turns = 0
        for i in range(1, path_length - 1):
            d_prev = (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])
            d_next = (path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
            if d_prev != d_next:
                turns += 1

        path_ratio = path_length / len(open_cells)
        turn_ratio = turns / max(1, path_length - 2)
        score = min(100.0, round(100.0 * (0.5 * path_ratio + 0.5 * turn_ratio), 2))
        self.complexity_score = score
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "turns": turns,
            "difficulty_level": self._difficulty(score),
            "start_point": list(start),
            "end_point": list(end),
        }
