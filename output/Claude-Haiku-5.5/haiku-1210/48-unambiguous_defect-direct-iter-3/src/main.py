"""Command-line demonstration of the maze generation and solving system."""

import os

from config import DATA_DIR
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator()
    generated = generator.generate("prim", 21, start_point=(0, 0), seed=7)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return

    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape[0]}x{maze.shape[1]} maze in {generated['generation_time']:.6f} s")
    print(f"Start {start}, end {end}")
    print("Validation:", MazeValidator().validate(maze, start, end)["message"])

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        result = finder.solve(algorithm, maze, start, end)
        print(
            f"{algorithm:>5}: found={result['found_solution']} "
            f"explored={result['explored_nodes_count']} length={result['path_length']} "
            f"time={result['search_time']:.6f}s"
        )

    report = PerformanceAnalyzer().compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], iterations=3)
    for line in report.get("recommendations", []):
        print("-", line)

    complexity = PerformanceAnalyzer().evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity: {complexity['complexity_score']} ({complexity['difficulty']})")

    manager = DataManager()
    saved = manager.save_maze(maze, os.path.join(DATA_DIR, "demo_maze.npy"), {"algorithm": "prim", "seed": 7})
    print(saved["message"])


if __name__ == "__main__":
    main()
