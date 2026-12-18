"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms.grid_utils import bfs_distances, coerce_maze, open_neighbors, prepare_search_inputs
from path_finder import SUPPORTED_ALGORITHMS, PathFinder

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) with a consistent heuristic",
}
SPACE_COMPLEXITY = {
    "dfs": "O(V) stack and visited matrix",
    "bfs": "O(V) queue and visited matrix",
    "astar": "O(V) open set, scores and visited matrices",
}
DIFFICULTY_THRESHOLDS = ((40.0, "easy"), (100.0, "medium"), (200.0, "hard"))


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a single maze.

    Attributes:
        iterations: number of timed repetitions per algorithm.
        algorithms: list of algorithm names used in the last comparison.
        path_finder: PathFinder instance used for the runs.
    """

    def __init__(self):
        self.iterations = 1
        self.algorithms = []
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=1):
        """Run each algorithm ``iterations`` times and build a comparison report.

        Returns:
            dict with time_statistics, explored_node_comparison,
            path_length_comparison, space_complexity, found_solution,
            complexity_notes, recommendations (list[str]) and error (None or message).
        """
        try:
            arr, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)):
            return self._failure("iterations must be an integer")
        if iterations < 1:
            return self._failure("iterations must be at least 1")
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._failure("algorithms must be a non-empty list")

        names = []
        for algorithm in algorithms:
            name = str(algorithm).lower()
            if name not in SUPPORTED_ALGORITHMS:
                return self._failure(f"unsupported algorithm '{algorithm}'")
            if name not in names:
                names.append(name)

        self.iterations = int(iterations)
        self.algorithms = names
        runs = {name: [self.path_finder.solve(name, arr, start, end)
                       for _ in range(self.iterations)] for name in names}

        time_stats, explored, lengths, found, space = {}, {}, {}, {}, {}
        for name in names:
            times = [run["search_time"] for run in runs[name]]
            time_stats[name] = {
                "mean": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "iterations": self.iterations,
            }
            explored[name] = statistics.mean(run["explored_nodes_count"] for run in runs[name])
            lengths[name] = runs[name][0]["path_length"]
            found[name] = runs[name][0]["found_solution"]
            space[name] = self._peak_memory(name, arr, start, end)

        recommendations = self._recommendations(names, time_stats, explored, lengths, found, space)
        return {
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_complexity": {
                name: {"peak_memory_bytes": space[name], "theoretical": SPACE_COMPLEXITY[name]}
                for name in names
            },
            "complexity_notes": {
                name: {"time": TIME_COMPLEXITY[name], "space": SPACE_COMPLEXITY[name]}
                for name in names
            },
            "recommendations": recommendations,
            "error": None,
        }

    def _peak_memory(self, name, arr, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.path_finder.solve(name, arr, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _recommendations(names, time_stats, explored, lengths, found, space):
        recs = []
        solved = [name for name in names if found[name]]
        if not solved:
            return ["No algorithm found a path: verify the start and end points and "
                    "that the maze is connected."]

        shortest = min(lengths[name] for name in solved)
        optimal = [name for name in solved if lengths[name] == shortest]
        if "bfs" in optimal or "astar" in optimal:
            names_text = ", ".join(name.upper() for name in optimal)
            recs.append(f"Shortest path length {shortest} was found by {names_text}; BFS and A* "
                        "guarantee the shortest path, so use them when optimality matters.")
        if "dfs" in solved and lengths["dfs"] > shortest:
            excess = (lengths["dfs"] - shortest) / shortest * 100.0
            recs.append(f"DFS returned a path of length {lengths['dfs']} versus the shortest "
                        f"{shortest} ({excess:.0f}% longer); DFS suits quick discovery of any "
                        "single path or tight memory budgets.")
        if "bfs" in solved and "astar" in solved:
            bfs_nodes = explored["bfs"]
            astar_nodes = explored["astar"]
            ratio = astar_nodes / bfs_nodes if bfs_nodes > 0 else 1.0
            if ratio < 0.8:
                recs.append(f"A* explored {ratio:.0%} of the nodes BFS explored "
                            f"({astar_nodes:.0f} vs {bfs_nodes:.0f}); prefer A* for large or "
                            "complex mazes.")
            else:
                recs.append(f"A* explored {ratio:.0%} of the nodes BFS explored on this maze, "
                            "so its advantage is small; BFS is adequate for small or open mazes.")
        fastest = min(solved, key=lambda name: time_stats[name]["mean"])
        recs.append(f"Fastest mean search time: {fastest.upper()} "
                    f"({time_stats[fastest]['mean'] * 1000:.3f} ms).")
        leanest = min(solved, key=lambda name: space[name])
        recs.append(f"Lowest peak memory: {leanest.upper()} ({space[leanest]} bytes).")
        recs.append("General guidance: DFS for quick single-path discovery with low memory, "
                    "BFS for shortest paths in multi-path mazes, A* for complex mazes where "
                    "minimizing node expansion matters.")
        return recs

    @staticmethod
    def _failure(message):
        return {
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_complexity": {},
            "complexity_notes": {},
            "recommendations": [],
            "error": message,
        }


class ComplexityEvaluator:
    """Assess how complex a maze is.

    Attributes:
        maze_matrix: maze supplied at construction (may be None).
    """

    def __init__(self, maze_matrix=None):
        self.maze_matrix = maze_matrix

    def evaluate(self, maze_matrix=None):
        """Evaluate complexity.

        The path length is the number of cells on the longest shortest path
        from the first open cell (row-major order). Branch points have three or
        more open neighbours and dead ends have exactly one. The complexity score
        is path_length + branch_points + dead_ends + 0.1 * open_cells, so larger
        mazes score higher.

        Returns:
            dict with complexity_score, path_length, branch_points, dead_ends,
            difficulty_level, open_cells and error.
        """
        source = maze_matrix if maze_matrix is not None else self.maze_matrix
        if source is None:
            return self._failure("no maze matrix provided")
        try:
            arr = coerce_maze(source)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))
        if not np.all((arr == 0) | (arr == 1)):
            return self._failure("maze matrix must contain only 0 and 1 values")

        mask = arr == 0
        open_cells = np.argwhere(mask)
        if len(open_cells) == 0:
            return self._failure("maze has no open path cells")

        start = (int(open_cells[0][0]), int(open_cells[0][1]))
        distances = bfs_distances(mask, start)
        farthest = max(distances, key=distances.get)
        path_length = distances[farthest] + 1

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = len(open_neighbors(mask, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = int(len(open_cells))
        score = round(path_length + branch_points + dead_ends + 0.1 * open_count, 2)
        return {
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "difficulty_level": self._difficulty(score),
            "open_cells": open_count,
            "error": None,
        }

    @staticmethod
    def _difficulty(score):
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                return label
        return "expert"

    @staticmethod
    def _failure(message):
        return {
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "unknown",
            "open_cells": 0,
            "error": message,
        }
