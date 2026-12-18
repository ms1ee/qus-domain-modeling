"""Command-line demonstration of the maze generation and solving system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from maze_generator import MazeGenerator  # noqa: E402
from path_finder import PathFinder  # noqa: E402
from utils.data_manager import DataManager  # noqa: E402
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer  # noqa: E402


def main():
    """Generate a maze, solve it, evaluate it and save it."""
    generator = MazeGenerator(seed=42)
    generated = generator.generate("dfs", 21)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return

    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f}s")

    solution = PathFinder().solve("astar", maze, start, end)
    if solution["success"]:
        print(f"A* found path of length {solution['path_length']}")
    else:
        print(f"Solving failed: {solution['error']}")

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, iterations=3)
    print(analyzer.format_report(report))

    complexity = ComplexityEvaluator().evaluate(maze)
    if complexity["success"]:
        print(
            f"Complexity score {complexity['complexity_score']} "
            f"({complexity['difficulty_level']})"
        )

    manager = DataManager()
    saved = manager.save_maze(maze, os.path.join("mazes", "demo_maze.npy"),
                              metadata={"algorithm": "dfs", "seed": 42})
    print("Saved maze:" if saved["success"] else "Save failed:",
          saved["path"] if saved["success"] else saved["error"])


if __name__ == "__main__":
    main()
