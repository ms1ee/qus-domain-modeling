"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import math
import tracemalloc
from collections import deque
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from algorithms.base import coerce_maze, iter_open_neighbors, validate_search_inputs
from path_finder import PathFinder

ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
SPACE_NOTES = {
    "dfs": "O(V) worst-case: explicit stack plus visited set",
    "bfs": "O(V) worst-case: FIFO queue plus visited set",
    "astar": "O(V) worst-case: priority queue plus g-cost map",
}


def _stats(values: Sequence[float]) -> Dict[str, float]:
    arr = np.asarray(values, dtype=float)
    return {
        "mean_s": float(arr.mean()),
        "min_s": float(arr.min()),
        "max_s": float(arr.max()),
        "std_s": float(arr.std()),
    }


class PerformanceAnalyzer:
    """Compares DFS, BFS and A* on the same maze and produces a report.

    Result dictionaries are keyed by the algorithm names exactly as the caller
    supplied them (for example "DFS", "BFS", "A*" or "astar").
    """

    def __init__(self) -> None:
        self.iterations: int = 1
        self.finder = PathFinder()

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[Sequence[str]] = None,
        iterations: int = 5,
    ) -> Dict[str, Any]:
        """Run each algorithm `iterations` times and build a comparison report."""
        try:
            return self._compare(maze_matrix, start_point, end_point, algorithms, iterations)
        except Exception as exc:  # noqa: BLE001 - keep API non-crashing
            return self._error(f"comparison failed: {exc}")

    def _compare(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[Sequence[str]],
        iterations: Any,
    ) -> Dict[str, Any]:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error("iterations must be a positive integer")
        self.iterations = int(iterations)

        if algorithms is None:
            algorithms = ["dfs", "bfs", "astar"]
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        names: List[str] = []
        display: Dict[str, str] = {}
        for algorithm in algorithms:
            name = PathFinder.normalize_name(algorithm)
            if name not in ALGORITHM_LABELS:
                return self._error(f"unsupported algorithm '{algorithm}'; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)
                display[name] = str(algorithm)
        if not names:
            return self._error("no algorithms specified")

        arr, start, end, err = validate_search_inputs(maze_matrix, start_point, end_point)
        if err:
            return self._error(err)

        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, int] = {}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}
        memory: Dict[str, int] = {}

        for name in names:
            times: List[float] = []
            last: Optional[Dict[str, Any]] = None
            for _ in range(self.iterations):
                last = self.finder.solve(name, arr, list(start), list(end))
                if last["error"]:
                    return self._error(last["error"])
                times.append(last["search_time"])
            assert last is not None

            started_here = not tracemalloc.is_tracing()
            if started_here:
                tracemalloc.start()
            try:
                tracemalloc.reset_peak()
                self.finder.solve(name, arr, list(start), list(end))
                _, peak = tracemalloc.get_traced_memory()
            finally:
                if started_here:
                    tracemalloc.stop()

            time_stats[name] = _stats(times)
            explored[name] = int(last["explored_nodes_count"])
            lengths[name] = int(last["path_length"])
            found[name] = bool(last["found_solution"])
            memory[name] = int(peak)

        recommendations = self._recommendations(names, time_stats, explored, lengths, found, memory)
        keys = [display[n] for n in names]
        return {
            "success": True,
            "error": None,
            "algorithms": keys,
            "iterations": self.iterations,
            "start_point": list(start),
            "end_point": list(end),
            "time_statistics": {display[n]: time_stats[n] for n in names},
            "explored_node_comparison": {display[n]: explored[n] for n in names},
            "path_length_comparison": {display[n]: lengths[n] for n in names},
            "found_solution": {display[n]: found[n] for n in names},
            "space_complexity": {
                display[n]: {"peak_memory_bytes": memory[n], "theoretical": SPACE_NOTES[n]}
                for n in names
            },
            "recommendations": recommendations,
        }

    @staticmethod
    def _recommendations(
        names: List[str],
        time_stats: Dict[str, Dict[str, float]],
        explored: Dict[str, int],
        lengths: Dict[str, int],
        found: Dict[str, bool],
        memory: Dict[str, int],
    ) -> List[str]:
        recs: List[str] = []
        found_names = [n for n in names if found[n]]
        if not found_names:
            return ["No algorithm found a path; check that the start and end points are connected."]

        label = ALGORITHM_LABELS
        fastest = min(found_names, key=lambda n: time_stats[n]["mean_s"])
        recs.append(
            f"{label[fastest]} had the lowest mean search time "
            f"({time_stats[fastest]['mean_s']:.6f} s) on this maze."
        )
        fewest = min(found_names, key=lambda n: explored[n])
        recs.append(f"{label[fewest]} explored the fewest nodes ({explored[fewest]}).")

        best_len = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == best_len]
        recs.append(
            f"Shortest path length found is {best_len} steps, by "
            + ", ".join(label[n] for n in optimal)
            + "; BFS and A* guarantee shortest paths."
        )
        for name in found_names:
            if lengths[name] > best_len:
                recs.append(
                    f"{label[name]} path is {lengths[name] - best_len} steps longer than the "
                    "shortest path; avoid it when the shortest route matters."
                )

        if "bfs" in found_names and "astar" in found_names and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of BFS's nodes while returning the same "
                    "optimal length; prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of BFS's nodes here; the heuristic pruned "
                    "little, so BFS is adequate for small or simple mazes."
                )

        lowest_mem = min(found_names, key=lambda n: memory[n])
        recs.append(
            f"{label[lowest_mem]} used the least peak memory ({memory[lowest_mem]} bytes); "
            "DFS is generally the most memory-efficient when any single path suffices."
        )
        recs.append(
            "Guidance: use BFS when the shortest path is required in multi-path mazes, "
            "A* for larger or complex mazes, and DFS when memory is limited and any path is acceptable."
        )
        return recs


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends.

    The score is a per-cell density of path length, branch points and dead ends,
    scaled by 1/sqrt(open_cells) so that the score reflects maze size: for
    comparable mazes, smaller mazes receive higher complexity scores.
    """

    def __init__(self, maze_matrix: Any = None) -> None:
        self.maze_matrix = maze_matrix

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "path_length": None,
            "branch_points": None,
            "dead_ends": None,
            "difficulty_level": None,
        }

    def evaluate(self, maze_matrix: Any = None) -> Dict[str, Any]:
        """Evaluate the complexity of a maze (0 = path, 1 = wall)."""
        try:
            source = maze_matrix if maze_matrix is not None else self.maze_matrix
            return self._evaluate(source)
        except Exception as exc:  # noqa: BLE001 - keep API non-crashing
            return self._error(f"evaluation failed: {exc}")

    def _evaluate(self, source: Any) -> Dict[str, Any]:
        arr, err = coerce_maze(source)
        if err:
            return self._error(err)
        self.maze_matrix = arr

        open_mask = arr == 0
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return self._error("maze has no open cells")

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbours = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (neighbours >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbours == 1)))

        start = tuple(int(v) for v in np.argwhere(open_mask)[0])
        passable = open_mask.tolist()
        dist = {start: 0}
        queue: deque = deque([start])
        while queue:
            node = queue.popleft()
            for nb in iter_open_neighbors(passable, node):
                if nb not in dist:
                    dist[nb] = dist[node] + 1
                    queue.append(nb)
        far = max(dist, key=lambda k: dist[k])
        path_length = int(dist[far])

        density = (path_length + branch_points + dead_ends) / open_cells
        score = round(100.0 * density * 10.0 / math.sqrt(open_cells), 2)
        if score < 30:
            difficulty = "Easy"
        elif score < 60:
            difficulty = "Medium"
        else:
            difficulty = "Hard"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": open_cells,
            "start_point": list(start),
            "end_point": list(far),
        }
