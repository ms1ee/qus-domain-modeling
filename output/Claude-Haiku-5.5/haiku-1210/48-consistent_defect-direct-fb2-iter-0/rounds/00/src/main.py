"""Demonstration entry point: generate, solve, save, reload and compare mazes."""

import os
import tempfile

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator(seed=42)
    generated = generator.generate("prim", 21)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f} s")
    print(f"Validation: {MazeValidator().validate(maze, start, end)['message']}")

    finder = PathFinder()
    for algo in PathFinder.SUPPORTED_ALGORITHMS:
        solved = finder.solve(algo, maze, start, end)
        print(f"{algo.upper():6s} found={solved['found_solution']} "
              f"explored={solved['explored_nodes_count']} length={solved['path_length']}")

    manager = DataManager()
    with tempfile.TemporaryDirectory() as tmp:
        saved = manager.save_maze_json(maze, os.path.join(tmp, "maze.json"))
        print(saved["message"] or saved["error"])
        loaded = manager.load_maze_npy(os.path.join(tmp, "missing.npy"))
        print(loaded["error"])

    report = PerformanceAnalyzer().compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    if report["success"]:
        print(report["report"])
        for rec in report["recommendations"]:
            print(" -", rec)
    complexity = PerformanceAnalyzer().evaluate_complexity(maze)
    print("Complexity:", complexity.get("complexity_score"), complexity.get("difficulty"))


if __name__ == "__main__":
    main()
