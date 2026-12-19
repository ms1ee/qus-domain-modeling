"""Command-line demonstration of the maze generation and solving system."""

import sys

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main(argv=None):
    """Generate a maze, validate it, solve it, analyse it and save it.

    Returns:
        int: Process exit code (0 on success, 1 on failure).
    """
    argv = sys.argv[1:] if argv is None else argv
    size = int(argv[0]) if argv and argv[0].isdigit() else 21

    generator = MazeGenerator(seed=42)
    generated = generator.generate("dfs", size)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return 1
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {generated['algorithm']} maze {maze.shape} "
          f"in {generated['generation_time']:.6f} s")

    report = MazeValidator().validate(maze, start, end)
    print(f"Validation: {report['message']}")

    finder = PathFinder()
    for algorithm in PathFinder.SUPPORTED_ALGORITHMS:
        result = finder.solve(algorithm, maze, start, end)
        print(f"{algorithm:>6}: found={result['found_solution']} "
              f"length={result['path_length']} explored={result['explored_nodes_count']}")

    analyzer = PerformanceAnalyzer()
    comparison = analyzer.compare_algorithms(maze, start, end, iterations=3)
    if comparison["success"]:
        print(comparison["report"])
        for item in comparison["recommendations"]:
            print(f"- {item}")
    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score {complexity['complexity_score']} "
              f"({complexity['difficulty']}), branch points {complexity['branch_points']}, "
              f"dead ends {complexity['dead_ends']}")

    saved = DataManager().save_maze(maze, "data/mazes/demo_maze.npy",
                                    metadata={"algorithm": generated["algorithm"]})
    print("Saved:" if saved["success"] else "Save failed:",
          saved["path"] if saved["success"] else saved["error"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
